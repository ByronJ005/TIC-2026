from datetime import date, datetime, timedelta
from typing import Callable, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.datetime_utils import (
    as_utc,
    compute_estimated_arrival,
    ecuador_local_date,
    ecuador_today,
    utc_now,
)
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ENTITY_TRIP,
    MARGEN_MINUTOS,
    TripStatus,
    TripType,
    compute_effective_status,
    validate_trip_reason,
)
from src.models.trip import Trip
from src.models.user import User, UserRole
from src.repositories.frequency_repository import FrequencyRepository
from src.repositories.trip_repository import TripRepository
from src.schemas.trip_schemas import (
    TripCreateExtra,
    TripListResponse,
    TripResponse,
    TripUpdate,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.notification_service import NotificationService
from src.services.trip_eligibility import (
    ERROR_OTHER_COOPERATIVA,
    evaluate_route_for_cooperativa,
    evaluate_surcharge_fare_for_cooperativa,
)
from src.services.trip_guard import TripReservationGuard, get_trip_guard
from src.services.trip_serializer import serialize_trip_snapshot, to_trip_response

ERROR_TRIP_NOT_FOUND = "El turno especificado no existe"
ERROR_DEPARTURE_IN_PAST = "La fecha y hora de salida no puede ser anterior al momento actual"
ERROR_TRIP_NOT_EDITABLE = (
    "Solo se pueden editar turnos cuyo estado efectivo sea PENDIENTE_BUS o PROGRAMADO"
)
ERROR_RESCHEDULE_REQUIRES_REASON = (
    "Reprogramar un turno con reservas vigentes exige ingresar un motivo"
)
ERROR_CATEGORY_OR_SURCHARGE_LOCKED_WITH_RESERVATIONS = (
    "No se puede cambiar la categoría o la tarifa de recargo de un turno con reservas vigentes"
)
ERROR_REGULAR_DEPARTURE_CONFLICT = (
    "Ya existe un turno regular activo para la misma ruta, categoría y hora de salida"
)


class TripService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        notification_service: Optional[NotificationService] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.repo = TripRepository(db)
        self.freq_repo = FrequencyRepository(db)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)
        self.notification_service = notification_service or NotificationService(db)
        self._now_provider = now_provider or utc_now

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
                reason=reason[:250],
            ),
        )
        raise HTTPException(status_code=status_code, detail=reason)

    def _ensure_own_trip(
        self,
        trip_id: int,
        current_user: User,
        action: str,
    ) -> Trip:
        trip = self.repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                action,
                ERROR_TRIP_NOT_FOUND,
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                action,
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip_id,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return trip

    def get_trip(self, trip_id: int, current_user: User) -> TripResponse:
        trip = self._ensure_own_trip(trip_id, current_user, "GET_TRIP")
        return to_trip_response(trip, now=self._now(), trip_guard=self.trip_guard)

    def list_trips(
        self,
        current_user: User,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        all_dates: bool = False,
        route_id: Optional[int] = None,
        bus_id: Optional[int] = None,
        bus_search: Optional[str] = None,
        status_filter: Optional[str] = None,
        trip_type: Optional[str] = None,
        service_category: Optional[str] = None,
        frequency_id: Optional[int] = None,
    ) -> TripListResponse:
        ref_now = self._now()
        if not all_dates and date_from is None and date_to is None:
            today = ecuador_today(ref_now)
            date_from = today
            date_to = today

        items = self.repo.list_by_cooperativa(
            current_user.cooperativa_id,
            now=ref_now,
            date_from=date_from,
            date_to=date_to,
            route_id=route_id,
            bus_id=bus_id,
            bus_search=bus_search,
            effective_status=status_filter,
            trip_type=trip_type,
            service_category=service_category,
            frequency_id=frequency_id,
        )
        coop_active = (
            bool(current_user.cooperativa.is_active)
            if getattr(current_user, "cooperativa", None) is not None
            else True
        )
        return TripListResponse(
            items=[
                to_trip_response(t, now=ref_now, trip_guard=self.trip_guard)
                for t in items
            ],
            total=len(items),
            cooperativa_is_active=coop_active,
        )

    def create_extra_trip(
        self,
        data: TripCreateExtra,
        current_user: User,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id

        if as_utc(data.departure_at) < as_utc(ref_now):  # type: ignore[operator]
            self._reject(current_user, "CREATE_EXTRA_TRIP", ERROR_DEPARTURE_IN_PAST)

        route_check = evaluate_route_for_cooperativa(self.db, coop_id, data.route_id)
        if not route_check.eligible:
            self._reject(
                current_user,
                "CREATE_EXTRA_TRIP",
                route_check.message or "Ruta no elegible",
                status_code=(
                    status.HTTP_403_FORBIDDEN
                    if route_check.is_forbidden
                    else VALIDATION_ERROR_STATUS
                ),
            )

        fare_check = evaluate_surcharge_fare_for_cooperativa(
            self.db,
            coop_id,
            data.surcharge_fare_id,
            service_category=data.service_category,
        )
        if not fare_check.eligible:
            self._reject(
                current_user,
                "CREATE_EXTRA_TRIP",
                fare_check.message or "Tarifa de recargo inválida",
                status_code=(
                    status.HTTP_403_FORBIDDEN
                    if fare_check.is_forbidden
                    else VALIDATION_ERROR_STATUS
                ),
            )

        assert route_check.route is not None
        dep_utc = as_utc(data.departure_at)
        assert dep_utc is not None
        arr_utc = compute_estimated_arrival(
            dep_utc, int(route_check.route.estimated_time_minutes)
        )

        trip = Trip(
            cooperativa_id=coop_id,
            route_id=data.route_id,
            frequency_id=None,
            departure_at=dep_utc,
            scheduled_at=dep_utc,
            estimated_arrival_at=arr_utc,
            trip_type=TripType.EXTRA.value,
            status=TripStatus.PENDIENTE_BUS.value,
            service_category=data.service_category,
            surcharge_fare_id=data.surcharge_fare_id,
            reason=data.reason,
        )
        self.db.add(trip)
        self.db.flush()

        warnings: List[str] = []
        if data.bus_id is not None:
            from src.schemas.trip_schemas import TripBusAssignManualRequest
            from src.services.trip_assignment_service import TripAssignmentService

            assign_svc = TripAssignmentService(
                self.db,
                trip_guard=self.trip_guard,
                now_provider=self._now_provider,
            )
            assigned_resp = assign_svc.assign_manual(
                trip.id,
                TripBusAssignManualRequest(
                    bus_id=data.bus_id,
                    acknowledge_continuity_warning=data.acknowledge_continuity_warning,
                ),
                current_user,
                commit=False,
            )
            warnings = assigned_resp.continuity_warnings

        snap = serialize_trip_snapshot(trip, ref_now)
        self.audit_service.record(
            user_id=current_user.id,
            action="CREATE_EXTRA_TRIP",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=trip.id,
            result="SUCCESS",
            details="Turno EXTRA registrado exitosamente",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
                reason=data.reason,
                new_value=snap,
            ),
        )
        self.db.commit()
        self.db.refresh(trip)
        return to_trip_response(
            trip,
            now=ref_now,
            trip_guard=self.trip_guard,
            continuity_warnings=warnings,
        )

    def update_trip(
        self,
        trip_id: int,
        data: TripUpdate,
        current_user: User,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        trip = self._ensure_own_trip(trip_id, current_user, "UPDATE_TRIP")
        eff_status = compute_effective_status(trip, ref_now)

        if eff_status not in (
            TripStatus.PENDIENTE_BUS.value,
            TripStatus.PROGRAMADO.value,
        ):
            self._reject(
                current_user,
                "UPDATE_TRIP",
                ERROR_TRIP_NOT_EDITABLE,
                entity_id=trip.id,
            )

        route_check = evaluate_route_for_cooperativa(self.db, coop_id, trip.route_id)
        if not route_check.eligible:
            self._reject(
                current_user,
                "UPDATE_TRIP",
                route_check.message or "Ruta no elegible",
                entity_id=trip.id,
            )
        assert route_check.route is not None

        count_res_fn = getattr(self.trip_guard, "count_trip_active_reservations", None)
        active_res_count = int(count_res_fn(trip.id)) if callable(count_res_fn) else 0

        new_dep = (
            as_utc(data.departure_at)
            if data.departure_at is not None
            else as_utc(trip.departure_at)
        )
        assert new_dep is not None
        dep_changed = new_dep != as_utc(trip.departure_at)

        new_category = (
            data.service_category
            if data.service_category is not None
            else trip.service_category
        )
        cat_changed = new_category != trip.service_category

        if data.clear_surcharge_fare:
            new_surcharge_id = None
        elif data.surcharge_fare_id is not None:
            new_surcharge_id = data.surcharge_fare_id
        else:
            new_surcharge_id = trip.surcharge_fare_id
        surcharge_changed = new_surcharge_id != trip.surcharge_fare_id

        if active_res_count > 0 and (cat_changed or surcharge_changed):
            self._reject(
                current_user,
                "UPDATE_TRIP",
                ERROR_CATEGORY_OR_SURCHARGE_LOCKED_WITH_RESERVATIONS,
                entity_id=trip.id,
            )

        if dep_changed:
            if new_dep < as_utc(ref_now):  # type: ignore[operator]
                self._reject(
                    current_user,
                    "UPDATE_TRIP",
                    ERROR_DEPARTURE_IN_PAST,
                    entity_id=trip.id,
                )
            if active_res_count > 0 and not data.reason:
                self._reject(
                    current_user,
                    "UPDATE_TRIP",
                    ERROR_RESCHEDULE_REQUIRES_REASON,
                    entity_id=trip.id,
                )

        if cat_changed or surcharge_changed:
            fare_check = evaluate_surcharge_fare_for_cooperativa(
                self.db,
                coop_id,
                new_surcharge_id,
                service_category=new_category,
            )
            if not fare_check.eligible:
                self._reject(
                    current_user,
                    "UPDATE_TRIP",
                    fare_check.message or "Tarifa de recargo inválida",
                    entity_id=trip.id,
                    status_code=(
                        status.HTTP_403_FORBIDDEN
                        if fare_check.is_forbidden
                        else VALIDATION_ERROR_STATUS
                    ),
                )

        if trip.trip_type == TripType.REGULAR.value and (dep_changed or cat_changed):
            if self.repo.exists_active_regular_at_departure(
                cooperativa_id=coop_id,
                route_id=trip.route_id,
                departure_at=new_dep,
                service_category=new_category,
                exclude_trip_id=trip.id,
            ):
                self._reject(
                    current_user,
                    "UPDATE_TRIP",
                    ERROR_REGULAR_DEPARTURE_CONFLICT,
                    entity_id=trip.id,
                )

        new_arr = (
            compute_estimated_arrival(
                new_dep, int(route_check.route.estimated_time_minutes)
            )
            if dep_changed
            else as_utc(trip.estimated_arrival_at)
        )
        assert new_arr is not None

        continuity_warnings: List[str] = []
        if dep_changed and trip.bus_id is not None:
            # Lock bus row and re-validate bus schedule overlap, continuity and pair coherence
            from src.models.bus import Bus

            self.db.query(Bus).filter(Bus.id == trip.bus_id).with_for_update().first()
            occupying = self.repo.list_bus_occupying_trips(
                trip.bus_id, now=ref_now, exclude_trip_ids=[trip.id]
            )
            new_end_with_margin = new_arr + timedelta(minutes=MARGEN_MINUTOS)
            for other in occupying:
                other_start = as_utc(other.departure_at)
                other_end = as_utc(other.estimated_arrival_at) + timedelta(  # type: ignore[operator]
                    minutes=MARGEN_MINUTOS
                )
                if new_dep < other_end and other_start < new_end_with_margin:  # type: ignore[operator]
                    self._reject(
                        current_user,
                        "UPDATE_TRIP",
                        "El nuevo horario se solapa con otro turno asignado al bus",
                        entity_id=trip.id,
                    )

            if trip.paired_trip_id is not None:
                paired = self.repo.get_by_id(trip.paired_trip_id)
                if paired is not None and paired.status != TripStatus.CANCELADO.value:
                    p_dep = as_utc(paired.departure_at)
                    p_arr = as_utc(paired.estimated_arrival_at)
                    assert p_dep is not None and p_arr is not None
                    if new_dep <= p_dep:
                        if p_dep < new_arr + timedelta(minutes=MARGEN_MINUTOS):
                            self._reject(
                                current_user,
                                "UPDATE_TRIP",
                                "La reprogramación infringe el horario del turno par de retorno",
                                entity_id=trip.id,
                            )
                    else:
                        if new_dep < p_arr + timedelta(minutes=MARGEN_MINUTOS):
                            self._reject(
                                current_user,
                                "UPDATE_TRIP",
                                "La reprogramación infringe la llegada del turno par de ida",
                                entity_id=trip.id,
                            )

            try:
                from src.services.trip_continuity import evaluate_bus_continuity

                cont_trips = self.repo.list_bus_trips_for_continuity(
                    trip.bus_id, now=ref_now, exclude_trip_ids=[trip.id]
                )
                cont_eval = evaluate_bus_continuity(
                    candidate_origin_id=route_check.route.origin_id,
                    candidate_destination_id=route_check.route.destination_id,
                    candidate_departure_at=new_dep,
                    candidate_arrival_at=new_arr,
                    bus_trips=cont_trips,
                    now=ref_now,
                    candidate_origin_name=route_check.route.origin.name
                    if route_check.route.origin
                    else None,
                    candidate_destination_name=route_check.route.destination.name
                    if route_check.route.destination
                    else None,
                )
                if cont_eval.blocked:
                    self._reject(
                        current_user,
                        "UPDATE_TRIP",
                        cont_eval.warnings[0]
                        if cont_eval.warnings
                        else "Incumplimiento de continuidad de ubicación del bus",
                        entity_id=trip.id,
                    )
                if cont_eval.warnings and not data.acknowledge_continuity_warning:
                    self._reject(
                        current_user,
                        "UPDATE_TRIP",
                        cont_eval.warnings[0],
                        entity_id=trip.id,
                    )
                continuity_warnings = cont_eval.warnings
            except ImportError:
                pass

        old_snap = serialize_trip_snapshot(trip, ref_now)
        try:
            trip.departure_at = new_dep
            trip.estimated_arrival_at = new_arr
            trip.service_category = new_category
            trip.surcharge_fare_id = new_surcharge_id
            if data.reason is not None:
                trip.reason = validate_trip_reason(data.reason, required=True)
            self.db.flush()

            new_snap = serialize_trip_snapshot(trip, ref_now)
            self.audit_service.record(
                user_id=current_user.id,
                action="RESCHEDULE_TRIP" if dep_changed else "UPDATE_TRIP",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=trip.id,
                result="SUCCESS",
                details=(
                    f"Turno actualizado exitosamente ({'; '.join(continuity_warnings)})"
                    if continuity_warnings
                    else "Turno actualizado exitosamente"
                ),
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    reason=data.reason,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )
            self.db.commit()
            self.db.refresh(trip)

            if dep_changed and active_res_count > 0:
                passengers_fn = getattr(
                    self.trip_guard, "get_affected_passengers_for_trip", None
                )
                affected_ids = (
                    passengers_fn(trip.id) if callable(passengers_fn) else []
                )
                if affected_ids:
                    self.notification_service.notify_users(
                        user_ids=affected_ids,
                        title="Reprogramación de turno",
                        message=(
                            f"Su turno en la ruta {route_check.route.name} fue reprogramado. "
                            f"Motivo: {data.reason}"
                        ),
                    )
                    self.db.commit()

            return to_trip_response(
                trip,
                now=ref_now,
                trip_guard=self.trip_guard,
                continuity_warnings=continuity_warnings,
            )
        except IntegrityError:
            self._reject(
                current_user,
                "UPDATE_TRIP",
                ERROR_REGULAR_DEPARTURE_CONFLICT,
                entity_id=trip.id,
            )

    def clear_deactivated_surcharge_fare(
        self,
        fare_id: int,
        cooperativa_id: int,
    ) -> tuple[int, int]:
        """
        Clears surcharge_fare_id on active frequencies and future pending/scheduled trips
        when a RECARGO fare is deactivated in Submodule 06.
        """
        cleared_freqs = self.freq_repo.clear_surcharge_fare(fare_id, cooperativa_id)
        cleared_trips = self.repo.clear_surcharge_fare_future_trips(
            fare_id, cooperativa_id, now=self._now()
        )
        return cleared_freqs, cleared_trips
