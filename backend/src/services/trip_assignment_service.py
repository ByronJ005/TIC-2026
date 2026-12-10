from datetime import datetime, timedelta
import random
from typing import Callable, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.buses import (
    BUS_STATUS_EN_REPOSO,
    BUS_STATUS_EN_SERVICIO,
    BUS_STATUS_INACTIVO,
)
from src.core.datetime_utils import as_utc, utc_now
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    ASSIGN_SIN_BUS_ELEGIBLE,
    AUDIT_MODULE_TURNOS,
    ContinuityMode,
    ENTITY_TRIP,
    MARGEN_MINUTOS,
    MODO_CONTINUIDAD,
    TripStatus,
    TripType,
    compute_effective_status,
)
from src.models.bus import Bus
from src.models.trip import Trip
from src.models.user import User, UserRole
from src.repositories.bus_repository import BusRepository
from src.repositories.trip_repository import TripRepository
from src.schemas.trip_schemas import (
    EligibleBusCandidateResponse,
    EligibleBusListResponse,
    TripBatchAssignItemResult,
    TripBatchAssignmentResponse,
    TripBusAssignManualRequest,
    TripBusBatchDirectRequest,
    TripBusReplaceRequest,
    TripPairLinkRequest,
    TripResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.trip_continuity import (
    ContinuityHistoryEntry,
    evaluate_bus_continuity,
    intervals_overlap,
    to_continuity_entry,
)
from src.services.trip_eligibility import (
    ERROR_OTHER_COOPERATIVA,
    evaluate_route_for_cooperativa,
)
from src.services.trip_guard import TripReservationGuard, get_trip_guard
from src.services.trip_seat_service import TripSeatService
from src.services.trip_serializer import serialize_trip_snapshot, to_trip_response

ERROR_BUS_NOT_FOUND = "El bus especificado no existe"
ERROR_TRIP_NOT_FOUND = "El turno especificado no existe"
ERROR_BUS_INACTIVE = "No se puede asignar un bus en estado INACTIVO"
ERROR_BUS_REPOSO_NOT_ALLOWED_REGULAR = (
    "En programación regular solo se permiten buses en estado EN_SERVICIO"
)
ERROR_BUS_OVERLAP = "El bus seleccionado presenta solapamiento de horario con otro turno asignado"
ERROR_REPLACEMENT_CAPACITY_INSUFFICIENT = (
    "El bus de reemplazo debe tener capacidad total igual o mayor que la del bus original"
)
ERROR_REPLACEMENT_ACTIVE_SEATS_INSUFFICIENT = (
    "El bus de reemplazo no cuenta con suficientes asientos activos para las reservas vigentes"
)
ERROR_UNASSIGN_WITH_RESERVATIONS = (
    "No se puede desasignar el bus de un turno con reservas vigentes; debe reemplazarlo por otro bus"
)
ERROR_CANNOT_CHANGE_BUS_IN_PROGRESS = (
    "No se puede cambiar ni quitar el bus de un turno en curso"
)


class TripAssignmentService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
        continuity_mode: str = MODO_CONTINUIDAD,
        rng: Optional[random.Random] = None,
        lock_observer: Optional[Callable[[List[int]], None]] = None,
    ):
        self.db = db
        self.trip_repo = TripRepository(db)
        self.bus_repo = BusRepository(db)
        self.seat_service = TripSeatService(db, now_provider=now_provider)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)
        self._now_provider = now_provider or utc_now
        self.continuity_mode = continuity_mode
        self._rng = rng
        self._lock_observer = lock_observer

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _resolve_role(user: User) -> str:
        roles = {r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])}
        if UserRole.ADMIN_COOPERATIVA.value in roles:
            return UserRole.ADMIN_COOPERATIVA.value
        return sorted(roles)[0] if roles else "UNKNOWN"

    def _reject(
        self,
        user: User,
        action: str,
        reason: str,
        *,
        entity_id: Optional[int] = None,
        status_code: int = VALIDATION_ERROR_STATUS,
        operation_id: Optional[str] = None,
    ) -> None:
        self.audit_service.record_after_rollback(
            user_id=user.id,
            action=action,
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=entity_id,
            result="REJECTED",
            details=reason,
            context=AuditContext(
                user_role=self._resolve_role(user),
                cooperativa_id=user.cooperativa_id,
                operation_id=operation_id,
                reason=reason[:250],
            ),
        )
        raise HTTPException(status_code=status_code, detail=reason)

    def _lock_buses_in_order(self, bus_ids: Sequence[int]) -> Dict[int, Bus]:
        ordered_ids = sorted({bid for bid in bus_ids if bid is not None})
        if self._lock_observer is not None and ordered_ids:
            self._lock_observer(ordered_ids)
        locked: Dict[int, Bus] = {}
        for bid in ordered_ids:
            bus = self.db.query(Bus).filter(Bus.id == bid).with_for_update().first()
            if bus is not None:
                locked[bid] = bus
        return locked

    @staticmethod
    def _allowed_bus_statuses_for_operation(
        trip: Trip,
        is_replacement: bool,
    ) -> Tuple[str, ...]:
        if is_replacement:
            return (BUS_STATUS_EN_SERVICIO, BUS_STATUS_EN_REPOSO)
        if trip.trip_type == TripType.EXTRA.value:
            return (BUS_STATUS_EN_REPOSO,)
        return (BUS_STATUS_EN_SERVICIO,)

    def _validate_bus_for_trip_or_pair(
        self,
        *,
        bus: Bus,
        trips_to_assign: Sequence[Trip],
        is_replacement: bool,
        now: datetime,
        allow_suspended_or_inactive_route: bool = False,
        acknowledge_continuity_warning: bool = False,
    ) -> Tuple[bool, Optional[str], List[str]]:
        if bus.status == BUS_STATUS_INACTIVO:
            return False, ERROR_BUS_INACTIVE, []

        primary = trips_to_assign[0]
        allowed_statuses = self._allowed_bus_statuses_for_operation(
            primary, is_replacement
        )
        if bus.status not in allowed_statuses:
            if not is_replacement and primary.trip_type == TripType.EXTRA.value:
                return False, "Los turnos EXTRA solo admiten buses en estado EN_REPOSO", []
            return False, ERROR_BUS_REPOSO_NOT_ALLOWED_REGULAR, []

        active_seats_count = sum(1 for s in (bus.seats or []) if s.is_active)

        for t in trips_to_assign:
            route_check = evaluate_route_for_cooperativa(
                self.db,
                t.cooperativa_id,
                t.route_id,
                allow_suspended_or_inactive=allow_suspended_or_inactive_route,
            )
            if not route_check.eligible:
                return False, route_check.message or "Ruta no elegible", []

            if is_replacement:
                required_total = max(
                    t.bus.seat_count if t.bus else 0,
                    t.original_bus.seat_count if t.original_bus else 0,
                )
                if bus.seat_count < required_total:
                    return False, ERROR_REPLACEMENT_CAPACITY_INSUFFICIENT, []
                count_fn = getattr(
                    self.trip_guard, "count_trip_active_reservations", None
                )
                active_res = int(count_fn(t.id)) if callable(count_fn) else 0
                if active_seats_count < active_res:
                    return False, ERROR_REPLACEMENT_ACTIVE_SEATS_INSUFFICIENT, []

        exclude_ids = [t.id for t in trips_to_assign]
        occupying = self.trip_repo.list_bus_occupying_trips(
            bus.id, now=now, exclude_trip_ids=exclude_ids
        )
        cont_history = [
            to_continuity_entry(x, now)
            for x in self.trip_repo.list_bus_trips_for_continuity(
                bus.id, now=now, exclude_trip_ids=exclude_ids
            )
        ]

        sorted_targets = sorted(
            trips_to_assign, key=lambda x: (as_utc(x.departure_at), x.id)  # type: ignore[arg-type]
        )
        all_warnings: List[str] = []

        for idx, t in enumerate(sorted_targets):
            for occ in occupying:
                if intervals_overlap(
                    t.departure_at,
                    t.estimated_arrival_at,
                    occ.departure_at,
                    occ.estimated_arrival_at,
                    margin_minutes=MARGEN_MINUTOS,
                ):
                    return False, ERROR_BUS_OVERLAP, []
            # Also check overlap between the two paired trips themselves
            for prev_t in sorted_targets[:idx]:
                if intervals_overlap(
                    t.departure_at,
                    t.estimated_arrival_at,
                    prev_t.departure_at,
                    prev_t.estimated_arrival_at,
                    margin_minutes=MARGEN_MINUTOS,
                ):
                    return False, ERROR_BUS_OVERLAP, []

            assert t.route is not None
            ev = evaluate_bus_continuity(
                candidate_origin_id=t.route.origin_id,
                candidate_destination_id=t.route.destination_id,
                candidate_departure_at=t.departure_at,
                candidate_arrival_at=t.estimated_arrival_at,
                bus_trips=cont_history,
                now=now,
                continuity_mode=self.continuity_mode,
                candidate_origin_name=t.route.origin.name if t.route.origin else None,
                candidate_destination_name=t.route.destination.name
                if t.route.destination
                else None,
            )
            if ev.blocked:
                return (
                    False,
                    ev.warnings[0]
                    if ev.warnings
                    else "Incumplimiento estricto de continuidad de ubicación del bus",
                    ev.warnings,
                )
            for w in ev.warnings:
                if w not in all_warnings:
                    all_warnings.append(w)

            cont_history.append(
                ContinuityHistoryEntry(
                    trip_id=t.id,
                    origin_id=t.route.origin_id,
                    destination_id=t.route.destination_id,
                    departure_at=as_utc(t.departure_at),  # type: ignore[arg-type]
                    estimated_arrival_at=as_utc(t.estimated_arrival_at),  # type: ignore[arg-type]
                    effective_status=TripStatus.PROGRAMADO.value,
                    origin_name=t.route.origin.name if t.route.origin else None,
                    destination_name=t.route.destination.name
                    if t.route.destination
                    else None,
                )
            )

        if all_warnings and not acknowledge_continuity_warning:
            return False, all_warnings[0], all_warnings

        return True, None, all_warnings

    def _collect_trip_with_pair(self, trip: Trip) -> List[Trip]:
        if trip.paired_trip_id is None:
            return [trip]
        paired = self.trip_repo.get_by_id(trip.paired_trip_id)
        if paired is None or paired.status == TripStatus.CANCELADO.value:
            return [trip]
        return [trip, paired]

    def list_eligible_buses(
        self,
        trip_id: int,
        current_user: User,
        *,
        for_replacement: bool = False,
    ) -> EligibleBusListResponse:
        ref_now = self._now()
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_TRIP_NOT_FOUND
            )
        if trip.cooperativa_id != current_user.cooperativa_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=ERROR_OTHER_COOPERATIVA
            )

        targets = self._collect_trip_with_pair(trip)
        buses, _ = self.bus_repo.list_by_cooperativa(current_user.cooperativa_id)
        candidates: List[EligibleBusCandidateResponse] = []

        for bus in buses:
            if for_replacement and bus.id == trip.bus_id and compute_effective_status(trip, ref_now) == TripStatus.PROGRAMADO.value:
                continue
            ok, _, warnings = self._validate_bus_for_trip_or_pair(
                bus=bus,
                trips_to_assign=targets,
                is_replacement=for_replacement,
                now=ref_now,
                acknowledge_continuity_warning=True,
            )
            if not ok:
                continue

            cont_hist = self.trip_repo.list_bus_trips_for_continuity(
                bus.id, now=ref_now, exclude_trip_ids=[t.id for t in targets]
            )
            assert trip.route is not None
            ev = evaluate_bus_continuity(
                candidate_origin_id=trip.route.origin_id,
                candidate_destination_id=trip.route.destination_id,
                candidate_departure_at=trip.departure_at,
                candidate_arrival_at=trip.estimated_arrival_at,
                bus_trips=cont_hist,
                now=ref_now,
                continuity_mode=self.continuity_mode,
                candidate_origin_name=trip.route.origin.name
                if trip.route.origin
                else None,
                candidate_destination_name=trip.route.destination.name
                if trip.route.destination
                else None,
            )
            active_seats = sum(1 for s in (bus.seats or []) if s.is_active)
            candidates.append(
                EligibleBusCandidateResponse(
                    bus_id=bus.id,
                    bus_number=bus.bus_number,
                    plate=bus.plate,
                    bus_type=bus.bus_type,
                    seat_count=bus.seat_count,
                    active_seats_count=active_seats,
                    status=bus.status,
                    logical_location_id=ev.logical_location_id,
                    logical_location_unknown=ev.location_unknown,
                    has_continuity_warning=len(warnings) > 0,
                    continuity_warnings=warnings,
                )
            )

        return EligibleBusListResponse(
            items=candidates,
            suggest_cancel=(for_replacement and len(candidates) == 0),
        )

    def _apply_bus_to_trips(
        self,
        *,
        trips: Sequence[Trip],
        bus: Bus,
        current_user: User,
        action: str,
        now: datetime,
        reason: Optional[str] = None,
        warnings: Optional[List[str]] = None,
        operation_id: Optional[str] = None,
    ) -> None:
        bus.has_trip_history = True
        warn_suffix = f" [Advertencia: {'; '.join(warnings)}]" if warnings else ""

        for t in trips:
            old_snap = serialize_trip_snapshot(t, now)
            if t.original_bus_id is None:
                t.original_bus_id = bus.id
            t.bus_id = bus.id
            t.status = TripStatus.PROGRAMADO.value
            t.affected_cause = None
            self.db.flush()
            self.seat_service.create_or_regenerate_inventory(
                t, bus, actor_user_id=current_user.id
            )
            new_snap = serialize_trip_snapshot(t, now)
            self.audit_service.record(
                user_id=current_user.id,
                action=action,
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=t.id,
                result="SUCCESS",
                details=f"Bus #{bus.bus_number} ({bus.plate}) asignado al turno #{t.id}{warn_suffix}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=current_user.cooperativa_id,
                    operation_id=operation_id,
                    reason=(reason or ("; ".join(warnings) if warnings else None)),
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )

    def assign_manual(
        self,
        trip_id: int,
        data: TripBusAssignManualRequest,
        current_user: User,
        *,
        allow_suspended_or_inactive_route: bool = False,
        commit: bool = True,
    ) -> TripResponse:
        ref_now = self._now()
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                ERROR_TRIP_NOT_FOUND,
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        eff = compute_effective_status(trip, ref_now)
        if eff != TripStatus.PENDIENTE_BUS.value:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                "Solo se puede realizar primera asignación sobre un turno en estado efectivo PENDIENTE_BUS",
                entity_id=trip.id,
            )

        locked_buses = self._lock_buses_in_order([data.bus_id])
        bus = locked_buses.get(data.bus_id)
        if bus is None:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                ERROR_BUS_NOT_FOUND,
                entity_id=trip.id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert bus is not None
        if bus.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        targets = self._collect_trip_with_pair(trip)
        for t in targets:
            if compute_effective_status(t, ref_now) != TripStatus.PENDIENTE_BUS.value:
                self._reject(
                    current_user,
                    "ASSIGN_TRIP_BUS",
                    "Ambos turnos del par deben encontrarse en estado efectivo PENDIENTE_BUS",
                    entity_id=t.id,
                )

        ok, err_msg, warnings = self._validate_bus_for_trip_or_pair(
            bus=bus,
            trips_to_assign=targets,
            is_replacement=False,
            now=ref_now,
            allow_suspended_or_inactive_route=allow_suspended_or_inactive_route,
            acknowledge_continuity_warning=data.acknowledge_continuity_warning,
        )
        if not ok:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS",
                err_msg or "El bus no cumple las condiciones de asignación",
                entity_id=trip.id,
            )

        self._apply_bus_to_trips(
            trips=targets,
            bus=bus,
            current_user=current_user,
            action="ASSIGN_TRIP_BUS",
            now=ref_now,
            warnings=warnings,
        )
        if commit:
            self.db.commit()
            self.db.refresh(trip)
        return to_trip_response(
            trip,
            now=ref_now,
            trip_guard=self.trip_guard,
            continuity_warnings=warnings,
        )

    def assign_direct_batch(
        self,
        data: TripBusBatchDirectRequest,
        current_user: User,
        *,
        operation_id: Optional[str] = None,
    ) -> TripBatchAssignmentResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        op_id = operation_id or uuid4().hex

        locked_buses = self._lock_buses_in_order([data.bus_id])
        bus = locked_buses.get(data.bus_id)
        if bus is None:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS_BATCH_DIRECT",
                ERROR_BUS_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
                operation_id=op_id,
            )
        assert bus is not None
        if bus.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "ASSIGN_TRIP_BUS_BATCH_DIRECT",
                ERROR_OTHER_COOPERATIVA,
                status_code=status.HTTP_403_FORBIDDEN,
                operation_id=op_id,
            )

        loaded_trips: List[Trip] = []
        for tid in data.trip_ids:
            t = self.trip_repo.get_by_id(tid)
            if t is None:
                self._reject(
                    current_user,
                    "ASSIGN_TRIP_BUS_BATCH_DIRECT",
                    f"El turno #{tid} no existe",
                    status_code=status.HTTP_404_NOT_FOUND,
                    operation_id=op_id,
                )
            assert t is not None
            if t.cooperativa_id != coop_id:
                self._reject(
                    current_user,
                    "ASSIGN_TRIP_BUS_BATCH_DIRECT",
                    ERROR_OTHER_COOPERATIVA,
                    status_code=status.HTTP_403_FORBIDDEN,
                    operation_id=op_id,
                )
            loaded_trips.append(t)

        sorted_trips = sorted(
            loaded_trips, key=lambda x: (as_utc(x.departure_at), x.id)  # type: ignore[arg-type]
        )
        processed_ids: set[int] = set()
        results_by_id: Dict[int, TripBatchAssignItemResult] = {}

        for t in sorted_trips:
            if t.id in processed_ids:
                continue

            targets = self._collect_trip_with_pair(t)
            if any(
                compute_effective_status(x, ref_now) != TripStatus.PENDIENTE_BUS.value
                for x in targets
            ):
                msg = "El turno no se encuentra en estado efectivo PENDIENTE_BUS"
                for x in targets:
                    results_by_id[x.id] = TripBatchAssignItemResult(
                        trip_id=x.id,
                        assigned=False,
                        reason_code="ESTADO_INVALIDO",
                        message=msg,
                    )
                    processed_ids.add(x.id)
                    self.audit_service.record(
                        user_id=current_user.id,
                        action="ASSIGN_TRIP_BUS_BATCH_DIRECT",
                        module=AUDIT_MODULE_TURNOS,
                        entity=ENTITY_TRIP,
                        entity_id=x.id,
                        result="REJECTED",
                        details=msg,
                        context=AuditContext(
                            user_role=self._resolve_role(current_user),
                            cooperativa_id=coop_id,
                            operation_id=op_id,
                            reason=msg,
                        ),
                    )
                continue

            ok, err_msg, warnings = self._validate_bus_for_trip_or_pair(
                bus=bus,
                trips_to_assign=targets,
                is_replacement=False,
                now=ref_now,
                acknowledge_continuity_warning=data.acknowledge_continuity_warning,
            )
            if not ok:
                msg = err_msg or "No se pudo asignar el bus al turno"
                for x in targets:
                    results_by_id[x.id] = TripBatchAssignItemResult(
                        trip_id=x.id,
                        assigned=False,
                        reason_code="NO_ASIGNABLE",
                        message=msg,
                        continuity_warnings=warnings,
                    )
                    processed_ids.add(x.id)
                    self.audit_service.record(
                        user_id=current_user.id,
                        action="ASSIGN_TRIP_BUS_BATCH_DIRECT",
                        module=AUDIT_MODULE_TURNOS,
                        entity=ENTITY_TRIP,
                        entity_id=x.id,
                        result="REJECTED",
                        details=msg,
                        context=AuditContext(
                            user_role=self._resolve_role(current_user),
                            cooperativa_id=coop_id,
                            operation_id=op_id,
                            reason=msg[:250],
                        ),
                    )
                continue

            self._apply_bus_to_trips(
                trips=targets,
                bus=bus,
                current_user=current_user,
                action="ASSIGN_TRIP_BUS_BATCH_DIRECT",
                now=ref_now,
                warnings=warnings,
                operation_id=op_id,
            )
            for x in targets:
                results_by_id[x.id] = TripBatchAssignItemResult(
                    trip_id=x.id,
                    assigned=True,
                    bus_id=bus.id,
                    bus_number=bus.bus_number,
                    bus_plate=bus.plate,
                    continuity_warnings=warnings,
                )
                processed_ids.add(x.id)

        self.db.commit()
        ordered_results = [results_by_id[tid] for tid in data.trip_ids if tid in results_by_id]
        assigned_count = sum(1 for r in ordered_results if r.assigned)
        return TripBatchAssignmentResponse(
            operation_id=op_id,
            assigned_count=assigned_count,
            unassigned_count=len(ordered_results) - assigned_count,
            results=ordered_results,
        )

    def link_trip_pair(
        self,
        outbound_trip_id: int,
        data: TripPairLinkRequest,
        current_user: User,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        outbound = self.trip_repo.get_by_id(outbound_trip_id)
        ret = self.trip_repo.get_by_id(data.return_trip_id)
        if outbound is None or ret is None:
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                ERROR_TRIP_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert outbound is not None and ret is not None
        if outbound.cooperativa_id != coop_id or ret.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                ERROR_OTHER_COOPERATIVA,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if outbound.id == ret.id:
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                "Un turno no puede enlazarse consigo mismo",
                entity_id=outbound.id,
            )
        if outbound.paired_trip_id is not None or ret.paired_trip_id is not None:
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                "Uno de los turnos ya cuenta con un turno par enlazado",
                entity_id=outbound.id,
            )

        assert outbound.route is not None and ret.route is not None
        if (
            outbound.route.origin_id != ret.route.destination_id
            or outbound.route.destination_id != ret.route.origin_id
        ):
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                "El turno de retorno debe tener el origen y el destino invertidos respecto al turno de ida",
                entity_id=outbound.id,
            )

        out_arr = as_utc(outbound.estimated_arrival_at)
        ret_dep = as_utc(ret.departure_at)
        assert out_arr is not None and ret_dep is not None
        if ret_dep < out_arr + timedelta(minutes=MARGEN_MINUTOS):
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                "La salida del turno de retorno debe ser mayor o igual a la llegada estimada de la ida más el margen",
                entity_id=outbound.id,
            )

        if (
            outbound.bus_id is not None
            and ret.bus_id is not None
            and outbound.bus_id != ret.bus_id
        ):
            self._reject(
                current_user,
                "LINK_TRIP_PAIR",
                "Ambos turnos del par deben tener asignado el mismo bus",
                entity_id=outbound.id,
            )

        # If one has a bus and the other is PENDIENTE_BUS, synchronize the bus atomically
        if outbound.bus_id is not None and ret.bus_id is None:
            locked = self._lock_buses_in_order([outbound.bus_id])
            bus = locked[outbound.bus_id]
            ok, err_msg, warnings = self._validate_bus_for_trip_or_pair(
                bus=bus,
                trips_to_assign=[ret],
                is_replacement=False,
                now=ref_now,
                acknowledge_continuity_warning=True,
            )
            if not ok:
                self._reject(
                    current_user,
                    "LINK_TRIP_PAIR",
                    err_msg or "El turno par no puede recibir el mismo bus",
                    entity_id=outbound.id,
                )
            self._apply_bus_to_trips(
                trips=[ret],
                bus=bus,
                current_user=current_user,
                action="ASSIGN_TRIP_BUS_PAIR",
                now=ref_now,
                warnings=warnings,
            )
        elif ret.bus_id is not None and outbound.bus_id is None:
            locked = self._lock_buses_in_order([ret.bus_id])
            bus = locked[ret.bus_id]
            ok, err_msg, warnings = self._validate_bus_for_trip_or_pair(
                bus=bus,
                trips_to_assign=[outbound],
                is_replacement=False,
                now=ref_now,
                acknowledge_continuity_warning=True,
            )
            if not ok:
                self._reject(
                    current_user,
                    "LINK_TRIP_PAIR",
                    err_msg or "El turno par no puede recibir el mismo bus",
                    entity_id=outbound.id,
                )
            self._apply_bus_to_trips(
                trips=[outbound],
                bus=bus,
                current_user=current_user,
                action="ASSIGN_TRIP_BUS_PAIR",
                now=ref_now,
                warnings=warnings,
            )

        outbound.paired_trip_id = ret.id
        ret.paired_trip_id = outbound.id
        self.db.flush()

        self.audit_service.record(
            user_id=current_user.id,
            action="LINK_TRIP_PAIR",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=outbound.id,
            result="SUCCESS",
            details=f"Turnos #{outbound.id} y #{ret.id} enlazados como par de ida y retorno",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
            ),
        )
        self.db.commit()
        self.db.refresh(outbound)
        return to_trip_response(outbound, now=ref_now, trip_guard=self.trip_guard)

    def unlink_trip_pair(self, trip_id: int, current_user: User) -> TripResponse:
        ref_now = self._now()
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "UNLINK_TRIP_PAIR",
                ERROR_TRIP_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                "UNLINK_TRIP_PAIR",
                ERROR_OTHER_COOPERATIVA,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if trip.paired_trip_id is not None:
            paired = self.trip_repo.get_by_id(trip.paired_trip_id)
            if paired is not None:
                paired.paired_trip_id = None
            trip.paired_trip_id = None
            self.db.flush()
            self.audit_service.record(
                user_id=current_user.id,
                action="UNLINK_TRIP_PAIR",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=trip.id,
                result="SUCCESS",
                details=f"Enlace de turno par eliminado en turno #{trip.id}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=current_user.cooperativa_id,
                ),
            )
            self.db.commit()
            self.db.refresh(trip)
        return to_trip_response(trip, now=ref_now, trip_guard=self.trip_guard)

    def replace_bus(
        self,
        trip_id: int,
        data: TripBusReplaceRequest,
        current_user: User,
        *,
        commit: bool = True,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                ERROR_TRIP_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        eff = compute_effective_status(trip, ref_now)
        if eff == TripStatus.EN_CURSO.value:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                ERROR_CANNOT_CHANGE_BUS_IN_PROGRESS,
                entity_id=trip.id,
            )
        if eff not in (
            TripStatus.PROGRAMADO.value,
            TripStatus.PENDIENTE_REPROGRAMACION.value,
        ):
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                "Solo se puede reemplazar el bus de un turno en estado efectivo PROGRAMADO o PENDIENTE_REPROGRAMACION",
                entity_id=trip.id,
            )

        targets = self._collect_trip_with_pair(trip)
        bus_ids_to_lock = [data.bus_id] + [
            t.bus_id for t in targets if t.bus_id is not None
        ]
        locked = self._lock_buses_in_order(bus_ids_to_lock)
        new_bus = locked.get(data.bus_id)
        if new_bus is None:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                ERROR_BUS_NOT_FOUND,
                entity_id=trip.id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert new_bus is not None
        if new_bus.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        for t in targets:
            t_eff = compute_effective_status(t, ref_now)
            if t_eff == TripStatus.EN_CURSO.value:
                self._reject(
                    current_user,
                    "REPLACE_TRIP_BUS",
                    ERROR_CANNOT_CHANGE_BUS_IN_PROGRESS,
                    entity_id=t.id,
                )
            if t_eff not in (
                TripStatus.PROGRAMADO.value,
                TripStatus.PENDIENTE_REPROGRAMACION.value,
            ):
                self._reject(
                    current_user,
                    "REPLACE_TRIP_BUS",
                    "El turno par no se encuentra en un estado elegible para reemplazo de bus",
                    entity_id=t.id,
                )

        ok, err_msg, warnings = self._validate_bus_for_trip_or_pair(
            bus=new_bus,
            trips_to_assign=targets,
            is_replacement=True,
            now=ref_now,
            acknowledge_continuity_warning=data.acknowledge_continuity_warning,
        )
        if not ok:
            self._reject(
                current_user,
                "REPLACE_TRIP_BUS",
                err_msg or "El bus de reemplazo no es elegible",
                entity_id=trip.id,
            )

        self._apply_bus_to_trips(
            trips=targets,
            bus=new_bus,
            current_user=current_user,
            action="REPLACE_TRIP_BUS",
            now=ref_now,
            reason=data.reason,
            warnings=warnings,
        )
        if commit:
            self.db.commit()
            self.db.refresh(trip)
        return to_trip_response(
            trip,
            now=ref_now,
            trip_guard=self.trip_guard,
            continuity_warnings=warnings,
        )

    def unassign_bus(
        self,
        trip_id: int,
        current_user: User,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "UNASSIGN_TRIP_BUS",
                ERROR_TRIP_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "UNASSIGN_TRIP_BUS",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        eff = compute_effective_status(trip, ref_now)
        if eff == TripStatus.EN_CURSO.value:
            self._reject(
                current_user,
                "UNASSIGN_TRIP_BUS",
                ERROR_CANNOT_CHANGE_BUS_IN_PROGRESS,
                entity_id=trip.id,
            )
        if eff != TripStatus.PROGRAMADO.value:
            self._reject(
                current_user,
                "UNASSIGN_TRIP_BUS",
                "Solo se puede desasignar el bus de un turno en estado efectivo PROGRAMADO",
                entity_id=trip.id,
            )

        targets = self._collect_trip_with_pair(trip)
        bus_ids = [t.bus_id for t in targets if t.bus_id is not None]
        self._lock_buses_in_order(bus_ids)

        count_fn = getattr(self.trip_guard, "count_trip_active_reservations", None)
        for t in targets:
            if compute_effective_status(t, ref_now) != TripStatus.PROGRAMADO.value:
                self._reject(
                    current_user,
                    "UNASSIGN_TRIP_BUS",
                    "El turno par no se encuentra en estado efectivo PROGRAMADO",
                    entity_id=t.id,
                )
            active_res = int(count_fn(t.id)) if callable(count_fn) else 0
            if active_res > 0:
                self._reject(
                    current_user,
                    "UNASSIGN_TRIP_BUS",
                    ERROR_UNASSIGN_WITH_RESERVATIONS,
                    entity_id=t.id,
                )

        for t in targets:
            old_snap = serialize_trip_snapshot(t, ref_now)
            self.seat_service.clear_inventory(t)
            t.bus_id = None
            t.original_bus_id = None
            t.status = TripStatus.PENDIENTE_BUS.value
            self.db.flush()
            new_snap = serialize_trip_snapshot(t, ref_now)
            self.audit_service.record(
                user_id=current_user.id,
                action="UNASSIGN_TRIP_BUS",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=t.id,
                result="SUCCESS",
                details=f"Bus desasignado del turno #{t.id}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )

        self.db.commit()
        self.db.refresh(trip)
        return to_trip_response(trip, now=ref_now, trip_guard=self.trip_guard)
