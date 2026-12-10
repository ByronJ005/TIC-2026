from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.buses import BUS_STATUS_INACTIVO
from src.core.datetime_utils import (
    as_utc,
    compute_estimated_arrival,
    ecuador_local_date,
    to_ecuador,
    utc_now,
)
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    AffectedCause,
    AutoCancelReason,
    CONFIRMACION_BAJA_EMERGENCIA,
    ENTITY_ROUTE_SUSPENSION,
    ENTITY_TRIP,
    MARGEN_MINUTOS,
    MOTIVO_BAJA_EMERGENCIA_MAX_LEN,
    MOTIVO_BAJA_EMERGENCIA_MIN_LEN,
    TripStatus,
    TripType,
    compute_effective_status,
    is_route_effectively_suspended,
    validate_trip_reason,
)
from src.models.bus import Bus
from src.models.route import CooperativaGeneralRoute, Route
from src.models.trip import Frequency, Trip
from src.models.user import User, UserRole
from src.repositories.frequency_repository import FrequencyRepository
from src.repositories.trip_repository import TripRepository
from src.schemas.trip_schemas import (
    AffectedTripBatchItemResult,
    AffectedTripBatchResolveRequest,
    AffectedTripBatchResolveResponse,
    AffectedTripResolveRequest,
    BusEmergencyDeactivationRequest,
    BusEmergencyDeactivationResponse,
    RouteSuspensionRequest,
    TripBusReplaceRequest,
    TripCancelRequest,
    TripInterruptRequest,
    TripListResponse,
    TripResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.notification_service import NotificationService
from src.services.trip_assignment_service import TripAssignmentService
from src.services.trip_continuity import evaluate_bus_continuity, intervals_overlap
from src.services.trip_eligibility import ERROR_OTHER_COOPERATIVA
from src.services.trip_guard import TripReservationGuard, get_trip_guard
from src.services.trip_lifecycle_service import TripLifecycleService
from src.services.trip_serializer import serialize_trip_snapshot, to_trip_response


class TripContingencyService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        notification_service: Optional[NotificationService] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.trip_repo = TripRepository(db)
        self.freq_repo = FrequencyRepository(db)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)
        self.notification_service = notification_service or NotificationService(db)
        self._now_provider = now_provider or utc_now

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _resolve_role(user: User, prefer_general: bool = False) -> str:
        roles = {r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])}
        if prefer_general and UserRole.ADMIN_GENERAL.value in roles:
            return UserRole.ADMIN_GENERAL.value
        if UserRole.ADMIN_COOPERATIVA.value in roles:
            return UserRole.ADMIN_COOPERATIVA.value
        if UserRole.ADMIN_GENERAL.value in roles:
            return UserRole.ADMIN_GENERAL.value
        return sorted(roles)[0] if roles else "UNKNOWN"

    def _reject(
        self,
        user: User,
        action: str,
        reason: str,
        *,
        entity: str = ENTITY_TRIP,
        entity_id: Optional[int] = None,
        cooperativa_id: Optional[int] = None,
        operation_id: Optional[str] = None,
        status_code: int = VALIDATION_ERROR_STATUS,
    ) -> None:
        self.audit_service.record_after_rollback(
            user_id=user.id,
            action=action,
            module=AUDIT_MODULE_TURNOS,
            entity=entity,
            entity_id=entity_id,
            result="REJECTED",
            details=reason,
            context=AuditContext(
                user_role=self._resolve_role(user),
                cooperativa_id=cooperativa_id
                if cooperativa_id is not None
                else user.cooperativa_id,
                operation_id=operation_id,
                reason=reason[:250],
            ),
        )
        raise HTTPException(status_code=status_code, detail=reason)

    def _break_pair_if_linked(self, trip: Trip) -> None:
        if trip.paired_trip_id is not None:
            paired = self.trip_repo.get_by_id(trip.paired_trip_id)
            if paired is not None:
                paired.paired_trip_id = None
            trip.paired_trip_id = None

    def _validate_emergency_credentials(
        self,
        reason: Optional[str],
        confirmation_text: Optional[str],
        user: User,
        action: str,
        entity: str,
        entity_id: Optional[int],
    ) -> str:
        try:
            validated_reason = validate_trip_reason(
                reason,
                min_len=MOTIVO_BAJA_EMERGENCIA_MIN_LEN,
                max_len=MOTIVO_BAJA_EMERGENCIA_MAX_LEN,
                required=True,
            )
            assert validated_reason is not None
        except ValueError as exc:
            self._reject(user, action, str(exc), entity=entity, entity_id=entity_id)
            raise

        if (confirmation_text or "").strip() != CONFIRMACION_BAJA_EMERGENCIA:
            self._reject(
                user,
                action,
                f"Debe escribir '{CONFIRMACION_BAJA_EMERGENCIA}' para confirmar la operación de emergencia",
                entity=entity,
                entity_id=entity_id,
            )
        return validated_reason

    # ------------------------------------------------------------------
    # 1. Bus normal deactivation, emergency deactivation & manual interruption
    # ------------------------------------------------------------------
    def handle_normal_bus_deactivation(
        self,
        bus: Bus,
        current_user: User,
    ) -> int:
        """
        Transitions future PROGRAMADO trips of `bus` to PENDIENTE_REPROGRAMACION (BAJA_BUS)
        within the caller's transaction (does not commit).
        """
        ref_now = self._now()
        candidates = (
            self.db.query(Trip)
            .filter(
                Trip.bus_id == bus.id,
                Trip.status == TripStatus.PROGRAMADO.value,
            )
            .all()
        )
        affected_count = 0
        for t in candidates:
            if compute_effective_status(t, ref_now) != TripStatus.PROGRAMADO.value:
                continue
            old_snap = serialize_trip_snapshot(t, ref_now)
            if t.original_bus_id is None:
                t.original_bus_id = bus.id
            t.status = TripStatus.PENDIENTE_REPROGRAMACION.value
            t.affected_cause = AffectedCause.BAJA_BUS.value
            self.db.flush()
            new_snap = serialize_trip_snapshot(t, ref_now)
            self.audit_service.record(
                user_id=current_user.id,
                action="AFFECT_TRIP_BY_BUS_DEACTIVATION",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=t.id,
                result="SUCCESS",
                details=f"Turno #{t.id} marcado PENDIENTE_REPROGRAMACION por baja de bus #{bus.bus_number}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=bus.cooperativa_id,
                    reason=AffectedCause.BAJA_BUS.value,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )
            affected_count += 1
        return affected_count

    def execute_emergency_bus_deactivation(
        self,
        bus_id: int,
        data: BusEmergencyDeactivationRequest,
        current_user: User,
    ) -> BusEmergencyDeactivationResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id

        bus = self.db.query(Bus).filter(Bus.id == bus_id).with_for_update().first()
        if bus is None:
            self._reject(
                current_user,
                "BAJA_EMERGENCIA",
                "El bus especificado no existe",
                entity="BUS",
                entity_id=bus_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert bus is not None
        if bus.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "BAJA_EMERGENCIA",
                ERROR_OTHER_COOPERATIVA,
                entity="BUS",
                entity_id=bus.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        validated_reason = self._validate_emergency_credentials(
            data.reason,
            data.confirmation_text,
            current_user,
            "BAJA_EMERGENCIA",
            "BUS",
            bus.id,
        )

        if bus.status == BUS_STATUS_INACTIVO:
            self._reject(
                current_user,
                "BAJA_EMERGENCIA",
                "El bus ya se encuentra en estado INACTIVO",
                entity="BUS",
                entity_id=bus.id,
            )

        candidates = (
            self.db.query(Trip)
            .filter(
                Trip.bus_id == bus.id,
                Trip.status.in_(
                    [TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value]
                ),
            )
            .all()
        )
        in_progress_trips = [
            t
            for t in candidates
            if compute_effective_status(t, ref_now) == TripStatus.EN_CURSO.value
        ]
        future_trips = [
            t
            for t in candidates
            if compute_effective_status(t, ref_now) == TripStatus.PROGRAMADO.value
        ]

        if not in_progress_trips:
            self._reject(
                current_user,
                "BAJA_EMERGENCIA",
                "La baja de emergencia solo aplica cuando el bus tiene un turno en curso",
                entity="BUS",
                entity_id=bus.id,
            )

        old_bus_status = bus.status
        bus.status = BUS_STATUS_INACTIVO
        self.db.flush()

        interrupted_ids: List[int] = []
        for t_ip in in_progress_trips:
            old_snap = serialize_trip_snapshot(t_ip, ref_now)
            self._break_pair_if_linked(t_ip)
            t_ip.status = TripStatus.INTERRUMPIDO.value
            t_ip.reason = validated_reason
            t_ip.affected_cause = None
            self.db.flush()
            new_snap = serialize_trip_snapshot(t_ip, ref_now)
            interrupted_ids.append(t_ip.id)
            self.audit_service.record(
                user_id=current_user.id,
                action="INTERRUMPIR",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=t_ip.id,
                result="SUCCESS",
                details=f"Turno #{t_ip.id} interrumpido por baja de emergencia de bus #{bus.bus_number}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    reason=validated_reason,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )

        for t_fut in future_trips:
            old_snap = serialize_trip_snapshot(t_fut, ref_now)
            if t_fut.original_bus_id is None:
                t_fut.original_bus_id = bus.id
            t_fut.status = TripStatus.PENDIENTE_REPROGRAMACION.value
            t_fut.affected_cause = AffectedCause.BAJA_BUS.value
            self.db.flush()
            new_snap = serialize_trip_snapshot(t_fut, ref_now)
            self.audit_service.record(
                user_id=current_user.id,
                action="AFFECT_TRIP_BY_BUS_DEACTIVATION",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=t_fut.id,
                result="SUCCESS",
                details=f"Turno #{t_fut.id} afectado por baja de emergencia de bus #{bus.bus_number}",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    reason=validated_reason,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )

        self.audit_service.record(
            user_id=current_user.id,
            action="BAJA_EMERGENCIA",
            module=AUDIT_MODULE_TURNOS,
            entity="BUS",
            entity_id=bus.id,
            result="SUCCESS",
            details=(
                f"Baja de emergencia ejecutada en bus #{bus.bus_number}: "
                f"{len(interrupted_ids)} turno(s) interrumpido(s), {len(future_trips)} futuro(s) afectado(s)"
            ),
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
                reason=validated_reason,
                old_value=old_bus_status,
                new_value=BUS_STATUS_INACTIVO,
            ),
        )
        self.db.commit()

        return BusEmergencyDeactivationResponse(
            bus_id=bus.id,
            bus_number=bus.bus_number,
            plate=bus.plate,
            new_bus_status=bus.status,
            interrupted_trip_ids=interrupted_ids,
            affected_future_trip_count=len(future_trips),
            can_create_rescue=False,
        )

    def interrupt_trip_manual(
        self,
        trip_id: int,
        data: TripInterruptRequest,
        current_user: User,
    ) -> TripResponse:
        ref_now = self._now()
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "INTERRUMPIR",
                "El turno especificado no existe",
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                "INTERRUMPIR",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        eff = compute_effective_status(trip, ref_now)
        if eff != TripStatus.EN_CURSO.value:
            self._reject(
                current_user,
                "INTERRUMPIR",
                "Solo se puede registrar una interrupción sobre un turno cuyo estado efectivo sea EN_CURSO",
                entity_id=trip.id,
            )

        old_snap = serialize_trip_snapshot(trip, ref_now)
        self._break_pair_if_linked(trip)
        trip.status = TripStatus.INTERRUMPIDO.value
        trip.reason = data.reason
        trip.affected_cause = None
        self.db.flush()
        new_snap = serialize_trip_snapshot(trip, ref_now)

        self.audit_service.record(
            user_id=current_user.id,
            action="INTERRUMPIR",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=trip.id,
            result="SUCCESS",
            details=f"Interrupción manual registrada en turno #{trip.id} (ubicación del bus pasa a DESCONOCIDA)",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=current_user.cooperativa_id,
                reason=data.reason,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )
        self.db.commit()
        self.db.refresh(trip)
        return to_trip_response(trip, now=ref_now, trip_guard=self.trip_guard)

    # ------------------------------------------------------------------
    # 2. Route permanent deactivation & temporary suspension (with cascade)
    # ------------------------------------------------------------------
    def _notify_coop_admins(
        self,
        coop_ids: List[int],
        title: str,
        message_builder: Callable[[int], str],
    ) -> None:
        if not coop_ids:
            return
        users = (
            self.db.query(User)
            .filter(
                User.cooperativa_id.in_(coop_ids),
                User.is_active.is_(True),
            )
            .all()
        )
        by_coop: Dict[int, List[int]] = {}
        for u in users:
            if u.cooperativa_id is None:
                continue
            roles = {
                r.value if hasattr(r, "value") else str(r) for r in (u.roles or [])
            }
            if UserRole.ADMIN_COOPERATIVA.value in roles:
                by_coop.setdefault(u.cooperativa_id, []).append(u.id)

        for cid, admin_ids in by_coop.items():
            msg = message_builder(cid)
            self.notification_service.notify_users(
                user_ids=admin_ids,
                title=title,
                message=msg,
                email_subject=title,
                email_body=msg,
            )

    def apply_route_deactivation_effects(
        self,
        route: Route,
        current_user: User,
        *,
        scope_cooperativa_id: Optional[int] = None,
        emergency: bool = False,
        reason: Optional[str] = None,
        confirmation_text: Optional[str] = None,
    ) -> Dict[int, Tuple[int, int]]:
        """
        Applies RN-21.4 when a route or cooperative adoption is deactivated:
        - Blocks normal deactivation if an EN_CURSO trip exists (unless emergency=True with reason + CONFIRMAR).
        - Future trips (PENDIENTE_BUS, PROGRAMADO, PENDIENTE_REPROGRAMACION) -> CANCELADO (RUTA_DESACTIVADA).
        - Active frequencies -> INACTIVA.
        - For general routes (scope_cooperativa_id is None), records one audit event per affected cooperative.
        Returns map: cooperativa_id -> (deactivated_frequencies_count, cancelled_trips_count).
        """
        ref_now = self._now()
        query = self.db.query(Trip).filter(
            Trip.route_id == route.id,
            Trip.status.in_(
                [
                    TripStatus.PENDIENTE_BUS.value,
                    TripStatus.PROGRAMADO.value,
                    TripStatus.PENDIENTE_REPROGRAMACION.value,
                    TripStatus.EN_CURSO.value,
                ]
            ),
        )
        if scope_cooperativa_id is not None:
            query = query.filter(Trip.cooperativa_id == scope_cooperativa_id)
        candidate_trips = query.all()

        in_progress = [
            t
            for t in candidate_trips
            if compute_effective_status(t, ref_now) == TripStatus.EN_CURSO.value
        ]
        future_trips = [
            t
            for t in candidate_trips
            if compute_effective_status(t, ref_now)
            in (
                TripStatus.PENDIENTE_BUS.value,
                TripStatus.PROGRAMADO.value,
                TripStatus.PENDIENTE_REPROGRAMACION.value,
            )
        ]

        if in_progress:
            if not emergency:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="La ruta tiene un turno en curso; la desactivación normal está bloqueada y solo procede por la vía de emergencia",
                )
            validated_reason = self._validate_emergency_credentials(
                reason,
                confirmation_text,
                current_user,
                "DEACTIVATE_ROUTE_EMERGENCY",
                ENTITY_ROUTE_SUSPENSION,
                route.id,
            )
            for t_ip in in_progress:
                self._break_pair_if_linked(t_ip)
                t_ip.status = TripStatus.INTERRUMPIDO.value
                t_ip.reason = validated_reason
                t_ip.affected_cause = None

        cancelled_by_coop: Dict[int, int] = {}
        for t_fut in future_trips:
            self._break_pair_if_linked(t_fut)
            t_fut.status = TripStatus.CANCELADO.value
            t_fut.cancel_reason = AutoCancelReason.RUTA_DESACTIVADA.value
            t_fut.affected_cause = None
            cancelled_by_coop[t_fut.cooperativa_id] = (
                cancelled_by_coop.get(t_fut.cooperativa_id, 0) + 1
            )

        freq_query = self.db.query(Frequency).filter(
            Frequency.route_id == route.id,
            Frequency.is_active.is_(True),
        )
        if scope_cooperativa_id is not None:
            freq_query = freq_query.filter(
                Frequency.cooperativa_id == scope_cooperativa_id
            )
        active_freqs = freq_query.all()
        freqs_by_coop: Dict[int, int] = {}
        for f in active_freqs:
            f.is_active = False
            freqs_by_coop[f.cooperativa_id] = (
                freqs_by_coop.get(f.cooperativa_id, 0) + 1
            )

        self.db.flush()

        # Determine affected cooperatives
        if scope_cooperativa_id is not None:
            target_coops = {scope_cooperativa_id}
        elif route.cooperativa_id is not None:
            target_coops = {route.cooperativa_id}
        else:
            adopting_rows = (
                self.db.query(CooperativaGeneralRoute.cooperativa_id)
                .filter(CooperativaGeneralRoute.route_id == route.id)
                .all()
            )
            target_coops = (
                {r[0] for r in adopting_rows}
                | set(cancelled_by_coop.keys())
                | set(freqs_by_coop.keys())
            )

        impact_map: Dict[int, Tuple[int, int]] = {}
        actor_role = self._resolve_role(
            current_user, prefer_general=(route.cooperativa_id is None and scope_cooperativa_id is None)
        )
        for cid in sorted(target_coops):
            f_cnt = freqs_by_coop.get(cid, 0)
            t_cnt = cancelled_by_coop.get(cid, 0)
            impact_map[cid] = (f_cnt, t_cnt)
            self.audit_service.record(
                user_id=current_user.id,
                action="DEACTIVATE_ROUTE_TURNOS_IMPACT",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
                result="SUCCESS",
                details=(
                    f"Impacto por desactivación de ruta '{route.name}': "
                    f"{f_cnt} frecuencia(s) desactivada(s), {t_cnt} turno(s) cancelado(s)"
                ),
                context=AuditContext(
                    user_role=actor_role,
                    cooperativa_id=cid,
                    reason=reason or AutoCancelReason.RUTA_DESACTIVADA.value,
                ),
            )

        return impact_map

    def suspend_route(
        self,
        route_id: int,
        data: RouteSuspensionRequest,
        current_user: User,
        *,
        is_general_route: bool,
    ) -> Route:
        ref_now = self._now()
        route = self.db.query(Route).filter(Route.id == route_id).with_for_update().first()
        if route is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La ruta especificada no existe",
            )

        if is_general_route:
            if route.cooperativa_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Ruta general no encontrada",
                )
        else:
            if route.cooperativa_id != current_user.cooperativa_id:
                self._reject(
                    current_user,
                    "SUSPENDER_RUTA",
                    ERROR_OTHER_COOPERATIVA,
                    entity=ENTITY_ROUTE_SUSPENSION,
                    entity_id=route.id,
                    status_code=status.HTTP_403_FORBIDDEN,
                )

        if not route.is_active:
            self._reject(
                current_user,
                "SUSPENDER_RUTA",
                "No se puede suspender una ruta inactiva",
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
            )
        if is_route_effectively_suspended(route, ref_now):
            self._reject(
                current_user,
                "SUSPENDER_RUTA",
                "La ruta ya se encuentra suspendida",
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
            )

        candidate_trips = (
            self.db.query(Trip)
            .filter(
                Trip.route_id == route.id,
                Trip.status.in_(
                    [TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value]
                ),
            )
            .all()
        )
        in_progress = [
            t
            for t in candidate_trips
            if compute_effective_status(t, ref_now) == TripStatus.EN_CURSO.value
        ]
        future_programado = [
            t
            for t in candidate_trips
            if compute_effective_status(t, ref_now) == TripStatus.PROGRAMADO.value
        ]

        if in_progress:
            if not data.emergency:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="La ruta tiene un turno en curso; la suspensión normal está bloqueada y requiere vía de emergencia",
                )
            validated_reason = self._validate_emergency_credentials(
                data.reason,
                data.confirmation_text,
                current_user,
                "SUSPENDER_RUTA",
                ENTITY_ROUTE_SUSPENSION,
                route.id,
            )
            for t_ip in in_progress:
                self._break_pair_if_linked(t_ip)
                t_ip.status = TripStatus.INTERRUMPIDO.value
                t_ip.reason = validated_reason
                t_ip.affected_cause = None

        affected_by_coop: Dict[int, int] = {}
        for t_fut in future_programado:
            t_fut.status = TripStatus.PENDIENTE_REPROGRAMACION.value
            t_fut.affected_cause = AffectedCause.SUSPENSION_RUTA.value
            affected_by_coop[t_fut.cooperativa_id] = (
                affected_by_coop.get(t_fut.cooperativa_id, 0) + 1
            )

        route.is_suspended = True
        route.suspended_reason = data.reason
        route.suspension_estimated_end = data.estimated_end_date
        route.suspended_at = ref_now
        route.suspended_by_user_id = current_user.id
        self.db.flush()

        if is_general_route:
            adopting_rows = (
                self.db.query(CooperativaGeneralRoute.cooperativa_id)
                .filter(
                    CooperativaGeneralRoute.route_id == route.id,
                    CooperativaGeneralRoute.is_active.is_(True),
                )
                .all()
            )
            target_coops = sorted(
                {r[0] for r in adopting_rows} | set(affected_by_coop.keys())
            )
            freqs_rows = (
                self.db.query(Frequency)
                .filter(
                    Frequency.route_id == route.id,
                    Frequency.is_active.is_(True),
                )
                .all()
            )
            freqs_by_coop: Dict[int, int] = {}
            for f in freqs_rows:
                freqs_by_coop[f.cooperativa_id] = (
                    freqs_by_coop.get(f.cooperativa_id, 0) + 1
                )

            actor_role = self._resolve_role(current_user, prefer_general=True)
            if not target_coops:
                self.audit_service.record(
                    user_id=current_user.id,
                    action="SUSPENDER_RUTA",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_ROUTE_SUSPENSION,
                    entity_id=route.id,
                    result="SUCCESS",
                    details=f"Ruta general '{route.name}' suspendida temporalmente",
                    context=AuditContext(
                        user_role=actor_role,
                        reason=data.reason,
                    ),
                )
            else:
                for cid in target_coops:
                    t_cnt = affected_by_coop.get(cid, 0)
                    f_cnt = freqs_by_coop.get(cid, 0)
                    self.audit_service.record(
                        user_id=current_user.id,
                        action="SUSPENDER_RUTA",
                        module=AUDIT_MODULE_TURNOS,
                        entity=ENTITY_ROUTE_SUSPENSION,
                        entity_id=route.id,
                        result="SUCCESS",
                        details=(
                            f"Ruta general '{route.name}' suspendida: "
                            f"{f_cnt} frecuencia(s) bloqueada(s), {t_cnt} turno(s) afectado(s)"
                        ),
                        context=AuditContext(
                            user_role=actor_role,
                            cooperativa_id=cid,
                            reason=data.reason,
                        ),
                    )
                self._notify_coop_admins(
                    target_coops,
                    "Ruta General Suspendida Temporalmente",
                    lambda cid: (
                        f"La ruta general '{route.name}' fue suspendida temporalmente. "
                        f"Frecuencias activas impactadas: {freqs_by_coop.get(cid, 0)}; "
                        f"turnos afectados: {affected_by_coop.get(cid, 0)}. Motivo: {data.reason}"
                    ),
                )
        else:
            assert route.cooperativa_id is not None
            t_cnt = affected_by_coop.get(route.cooperativa_id, 0)
            self.audit_service.record(
                user_id=current_user.id,
                action="SUSPENDER_RUTA",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
                result="SUCCESS",
                details=f"Ruta específica '{route.name}' suspendida ({t_cnt} turno(s) afectado(s))",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=route.cooperativa_id,
                    reason=data.reason,
                ),
            )

        self.db.commit()
        self.db.refresh(route)
        return route

    def lift_route_suspension(
        self,
        route_id: int,
        current_user: User,
        *,
        is_general_route: bool,
    ) -> Route:
        route = self.db.query(Route).filter(Route.id == route_id).with_for_update().first()
        if route is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La ruta especificada no existe",
            )
        if is_general_route:
            if route.cooperativa_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Ruta general no encontrada",
                )
        else:
            if route.cooperativa_id != current_user.cooperativa_id:
                self._reject(
                    current_user,
                    "LEVANTAR_SUSPENSION",
                    ERROR_OTHER_COOPERATIVA,
                    entity=ENTITY_ROUTE_SUSPENSION,
                    entity_id=route.id,
                    status_code=status.HTTP_403_FORBIDDEN,
                )

        if not is_route_effectively_suspended(route, self._now()):
            self._reject(
                current_user,
                "LEVANTAR_SUSPENSION",
                "La ruta no se encuentra suspendida",
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
            )

        prev_reason = route.suspended_reason
        route.is_suspended = False
        route.suspended_reason = None
        route.suspension_estimated_end = None
        route.suspended_at = None
        route.suspended_by_user_id = None
        self.db.flush()

        if is_general_route:
            adopting_rows = (
                self.db.query(CooperativaGeneralRoute.cooperativa_id)
                .filter(
                    CooperativaGeneralRoute.route_id == route.id,
                    CooperativaGeneralRoute.is_active.is_(True),
                )
                .all()
            )
            target_coops = sorted({r[0] for r in adopting_rows})
            actor_role = self._resolve_role(current_user, prefer_general=True)
            if not target_coops:
                self.audit_service.record(
                    user_id=current_user.id,
                    action="LEVANTAR_SUSPENSION",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_ROUTE_SUSPENSION,
                    entity_id=route.id,
                    result="SUCCESS",
                    details=f"Suspensión levantada en ruta general '{route.name}'",
                    context=AuditContext(
                        user_role=actor_role,
                        old_value=prev_reason,
                    ),
                )
            else:
                for cid in target_coops:
                    self.audit_service.record(
                        user_id=current_user.id,
                        action="LEVANTAR_SUSPENSION",
                        module=AUDIT_MODULE_TURNOS,
                        entity=ENTITY_ROUTE_SUSPENSION,
                        entity_id=route.id,
                        result="SUCCESS",
                        details=f"Suspensión levantada en ruta general '{route.name}'",
                        context=AuditContext(
                            user_role=actor_role,
                            cooperativa_id=cid,
                            old_value=prev_reason,
                        ),
                    )
                self._notify_coop_admins(
                    target_coops,
                    "Suspensión de Ruta General Levantada",
                    lambda _cid: (
                        f"La suspensión temporal de la ruta general '{route.name}' ha sido levantada. "
                        "Puede resolver sus turnos afectados desde 'Turnos afectados'."
                    ),
                )
        else:
            self.audit_service.record(
                user_id=current_user.id,
                action="LEVANTAR_SUSPENSION",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_ROUTE_SUSPENSION,
                entity_id=route.id,
                result="SUCCESS",
                details=f"Suspensión levantada en ruta específica '{route.name}'",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=route.cooperativa_id,
                    old_value=prev_reason,
                ),
            )

        self.db.commit()
        self.db.refresh(route)
        return route

    # ------------------------------------------------------------------
    # 3. Affected trips view & resolution (RN-21.5)
    # ------------------------------------------------------------------
    def list_affected_trips(
        self,
        current_user: User,
        *,
        affected_cause: Optional[str] = None,
        route_id: Optional[int] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> TripListResponse:
        ref_now = self._now()
        items = self.trip_repo.list_by_cooperativa(
            current_user.cooperativa_id,
            now=ref_now,
            date_from=date_from,
            date_to=date_to,
            route_id=route_id,
            effective_status=TripStatus.PENDIENTE_REPROGRAMACION.value,
            affected_cause=affected_cause,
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

    def _notify_resolved_passengers(self, trip: Trip, detail_msg: str) -> None:
        passengers_fn = getattr(
            self.trip_guard, "get_affected_passengers_for_trip", None
        )
        affected_ids = list(passengers_fn(trip.id)) if callable(passengers_fn) else []
        if affected_ids:
            route_name = trip.route.name if trip.route else f"#{trip.route_id}"
            self.notification_service.notify_users(
                user_ids=affected_ids,
                title="Actualización de turno afectado",
                message=f"Su turno en la ruta {route_name} fue actualizado: {detail_msg}",
            )

    def resolve_affected_trip(
        self,
        trip_id: int,
        data: AffectedTripResolveRequest,
        current_user: User,
        *,
        commit: bool = True,
        operation_id: Optional[str] = None,
    ) -> TripResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El turno afectado especificado no existe",
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert trip is not None
        if trip.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )

        eff = compute_effective_status(trip, ref_now)
        if eff != TripStatus.PENDIENTE_REPROGRAMACION.value:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El turno no se encuentra en estado efectivo PENDIENTE_REPROGRAMACION",
                entity_id=trip.id,
            )

        act = data.action.strip().upper()
        if act not in ("REEMPLAZAR_BUS", "CAMBIAR_HORARIO", "REANUDAR", "CANCELAR"):
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "Acción de resolución inválida",
                entity_id=trip.id,
            )

        if act == "CANCELAR":
            if not data.reason:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "La cancelación exige un motivo obligatorio",
                    entity_id=trip.id,
                )
            try:
                val_reason = validate_trip_reason(data.reason, required=True)
                assert val_reason is not None
            except ValueError as exc:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    str(exc),
                    entity_id=trip.id,
                )
            life = TripLifecycleService(
                self.db,
                trip_guard=self.trip_guard,
                notification_service=self.notification_service,
                now_provider=self._now_provider,
            )
            return life.cancel_trip(
                trip.id,
                TripCancelRequest(reason=val_reason),
                current_user,
                commit=commit,
                operation_id=operation_id,
            )

        if act == "REEMPLAZAR_BUS":
            if data.bus_id is None:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "Debe seleccionar el bus de reemplazo",
                    entity_id=trip.id,
                )
            assign_svc = TripAssignmentService(
                self.db,
                trip_guard=self.trip_guard,
                now_provider=self._now_provider,
            )
            resp = assign_svc.replace_bus(
                trip.id,
                TripBusReplaceRequest(
                    bus_id=data.bus_id,
                    reason=data.reason,
                    acknowledge_continuity_warning=data.acknowledge_continuity_warning,
                ),
                current_user,
                commit=commit,
            )
            self._notify_resolved_passengers(trip, "Reemplazo de unidad de transporte")
            if commit:
                self.db.commit()
            return resp

        route = trip.route
        assert route is not None

        if act == "REANUDAR":
            if trip.affected_cause != AffectedCause.SUSPENSION_RUTA.value:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "La acción 'Reanudar sin cambios' solo aplica a turnos afectados por SUSPENSION_RUTA",
                    entity_id=trip.id,
                )
            if is_route_effectively_suspended(route, ref_now) or not route.is_active:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "No se puede reanudar sin cambios mientras la ruta continúe suspendida o inactiva",
                    entity_id=trip.id,
                )
            if as_utc(trip.departure_at) <= as_utc(ref_now):  # type: ignore[operator]
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "No se puede reanudar un turno cuya hora de salida ya pasó",
                    entity_id=trip.id,
                )
            if trip.bus is None or trip.bus.status == BUS_STATUS_INACTIVO:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "El bus original ya no se encuentra activo; debe reemplazarlo",
                    entity_id=trip.id,
                )

            self.db.query(Bus).filter(Bus.id == trip.bus.id).with_for_update().first()
            occupying = self.trip_repo.list_bus_occupying_trips(
                trip.bus.id, now=ref_now, exclude_trip_ids=[trip.id]
            )
            for occ in occupying:
                if intervals_overlap(
                    trip.departure_at,
                    trip.estimated_arrival_at,
                    occ.departure_at,
                    occ.estimated_arrival_at,
                ):
                    self._reject(
                        current_user,
                        "RESOLVE_AFFECTED_TRIP",
                        "El bus original ahora presenta solapamiento en ese horario",
                        entity_id=trip.id,
                    )

            old_snap = serialize_trip_snapshot(trip, ref_now)
            trip.status = TripStatus.PROGRAMADO.value
            trip.affected_cause = None
            self.db.flush()
            new_snap = serialize_trip_snapshot(trip, ref_now)
            self.audit_service.record(
                user_id=current_user.id,
                action="RESUME_AFFECTED_TRIP",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=trip.id,
                result="SUCCESS",
                details=f"Turno #{trip.id} reanudado sin cambios tras levantarse la suspensión",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    operation_id=operation_id,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )
            self._notify_resolved_passengers(trip, "Turno reanudado en su horario habitual")
            if commit:
                self.db.commit()
                self.db.refresh(trip)
            return to_trip_response(trip, now=ref_now, trip_guard=self.trip_guard)

        # act == "CAMBIAR_HORARIO"
        if data.departure_at is None:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "Debe indicar la nueva fecha y hora de salida",
                entity_id=trip.id,
            )
        new_dep = as_utc(data.departure_at)
        assert new_dep is not None
        if new_dep < as_utc(ref_now):  # type: ignore[operator]
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "La nueva fecha y hora de salida no puede ser anterior al momento actual",
                entity_id=trip.id,
            )

        if not route.is_active:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "La ruta del turno se encuentra desactivada",
                entity_id=trip.id,
            )
        if is_route_effectively_suspended(route, ref_now):
            if route.suspension_estimated_end is None:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "La ruta está suspendida sin fecha estimada de fin; levante la suspensión primero o cancele el turno",
                    entity_id=trip.id,
                )
            if ecuador_local_date(new_dep) < route.suspension_estimated_end:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    f"La nueva fecha debe ser igual o posterior a la fecha estimada de fin de la suspensión ({route.suspension_estimated_end.isoformat()})",
                    entity_id=trip.id,
                )

        if trip.trip_type == TripType.REGULAR.value:
            if self.trip_repo.exists_active_regular_at_departure(
                cooperativa_id=coop_id,
                route_id=trip.route_id,
                departure_at=new_dep,
                service_category=trip.service_category,
                exclude_trip_id=trip.id,
            ):
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "Ya existe un turno regular activo para esa ruta, categoría y horario",
                    entity_id=trip.id,
                )

        target_bus_id = data.bus_id if data.bus_id is not None else trip.bus_id
        if (
            trip.affected_cause == AffectedCause.BAJA_BUS.value
            and data.bus_id is None
        ):
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "Al resolver un turno afectado por BAJA_BUS cambiando horario debe elegir un bus elegible",
                entity_id=trip.id,
            )
        if target_bus_id is None:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El turno requiere un bus elegible para regresar a PROGRAMADO",
                entity_id=trip.id,
            )

        bus = self.db.query(Bus).filter(Bus.id == target_bus_id).with_for_update().first()
        if bus is None:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El bus seleccionado no existe",
                entity_id=trip.id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        assert bus is not None
        if bus.cooperativa_id != coop_id:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if bus.status == BUS_STATUS_INACTIVO:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El bus seleccionado se encuentra INACTIVO",
                entity_id=trip.id,
            )

        required_cap = max(
            trip.bus.seat_count if trip.bus else 0,
            trip.original_bus.seat_count if trip.original_bus else 0,
        )
        if bus.seat_count < required_cap:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                "El bus seleccionado tiene menor capacidad que el bus original",
                entity_id=trip.id,
            )

        new_arr = compute_estimated_arrival(new_dep, int(route.estimated_time_minutes))
        occupying = self.trip_repo.list_bus_occupying_trips(
            bus.id, now=ref_now, exclude_trip_ids=[trip.id]
        )
        for occ in occupying:
            if intervals_overlap(
                new_dep,
                new_arr,
                occ.departure_at,
                occ.estimated_arrival_at,
                margin_minutes=MARGEN_MINUTOS,
            ):
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP",
                    "El bus presenta solapamiento en el nuevo horario seleccionado",
                    entity_id=trip.id,
                )

        cont_trips = self.trip_repo.list_bus_trips_for_continuity(
            bus.id, now=ref_now, exclude_trip_ids=[trip.id]
        )
        ev = evaluate_bus_continuity(
            candidate_origin_id=route.origin_id,
            candidate_destination_id=route.destination_id,
            candidate_departure_at=new_dep,
            candidate_arrival_at=new_arr,
            bus_trips=cont_trips,
            now=ref_now,
            candidate_origin_name=route.origin.name if route.origin else None,
            candidate_destination_name=route.destination.name
            if route.destination
            else None,
        )
        if ev.blocked:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                ev.warnings[0] if ev.warnings else "Continuidad de ubicación inválida",
                entity_id=trip.id,
            )
        if ev.warnings and not data.acknowledge_continuity_warning:
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP",
                ev.warnings[0],
                entity_id=trip.id,
            )

        was_route_suspension = (
            trip.affected_cause == AffectedCause.SUSPENSION_RUTA.value
        )
        old_snap = serialize_trip_snapshot(trip, ref_now)
        bus_changed = bus.id != trip.bus_id
        bus.has_trip_history = True
        if trip.original_bus_id is None:
            trip.original_bus_id = bus.id
        trip.bus_id = bus.id
        trip.departure_at = new_dep
        trip.estimated_arrival_at = new_arr
        trip.status = TripStatus.PROGRAMADO.value
        trip.affected_cause = None
        if data.reason:
            trip.reason = validate_trip_reason(data.reason, required=True)
        self.db.flush()

        if bus_changed:
            from src.services.trip_seat_service import TripSeatService

            TripSeatService(
                self.db, now_provider=self._now_provider
            ).create_or_regenerate_inventory(trip, bus, actor_user_id=current_user.id)

        new_snap = serialize_trip_snapshot(trip, ref_now)
        self.audit_service.record(
            user_id=current_user.id,
            action="RESOLVE_AFFECTED_TRIP",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=trip.id,
            result="SUCCESS",
            details=f"Turno afectado #{trip.id} reprogramado exitosamente",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
                operation_id=operation_id,
                reason=data.reason,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )
        if was_route_suspension:
            ec_dep = to_ecuador(new_dep)
            formatted_dep = ec_dep.strftime("%d/%m/%Y %H:%M") if ec_dep else new_dep.isoformat()
            self._notify_resolved_passengers(
                trip,
                f"Nuevo horario asignado: {formatted_dep} (hora Ecuador). "
                "Si no está de acuerdo con el nuevo horario, puede cancelar el turno reprogramado "
                "y reservar en otras rutas alternas disponibles.",
            )
        else:
            self._notify_resolved_passengers(trip, "Cambio de fecha y hora de salida")
        if commit:
            self.db.commit()
            self.db.refresh(trip)
        return to_trip_response(
            trip,
            now=ref_now,
            trip_guard=self.trip_guard,
            continuity_warnings=ev.warnings,
        )

    def resolve_affected_trips_batch(
        self,
        data: AffectedTripBatchResolveRequest,
        current_user: User,
    ) -> AffectedTripBatchResolveResponse:
        coop_id = current_user.cooperativa_id
        op_id = uuid4().hex
        act = data.action.strip().upper()

        if act not in ("DESPLAZAR_DIAS", "CANCELAR"):
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP_BATCH",
                "La acción en lote debe ser DESPLAZAR_DIAS o CANCELAR",
            )
        if act == "DESPLAZAR_DIAS" and (
            data.days_offset is None or data.days_offset <= 0
        ):
            self._reject(
                current_user,
                "RESOLVE_AFFECTED_TRIP_BATCH",
                "Debe indicar una cantidad de días mayor a 0 para desplazar los turnos",
            )

        loaded_meta: List[Tuple[int, datetime]] = []
        for tid in data.trip_ids:
            t = self.trip_repo.get_by_id(tid)
            if t is None:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP_BATCH",
                    f"El turno #{tid} no existe",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            assert t is not None
            if t.cooperativa_id != coop_id:
                self._reject(
                    current_user,
                    "RESOLVE_AFFECTED_TRIP_BATCH",
                    ERROR_OTHER_COOPERATIVA,
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            dep_utc = as_utc(t.departure_at)
            assert dep_utc is not None
            loaded_meta.append((t.id, dep_utc))

        results: List[AffectedTripBatchItemResult] = []
        for tid, orig_dep in loaded_meta:
            try:
                if act == "CANCELAR":
                    single_req = AffectedTripResolveRequest(
                        action="CANCELAR",
                        reason=data.reason,
                    )
                else:
                    assert data.days_offset is not None
                    shifted_dep = orig_dep + timedelta(days=int(data.days_offset))
                    single_req = AffectedTripResolveRequest(
                        action="CAMBIAR_HORARIO",
                        departure_at=shifted_dep,
                        reason=data.reason,
                        acknowledge_continuity_warning=True,
                    )
                resolved_resp = self.resolve_affected_trip(
                    tid,
                    single_req,
                    current_user,
                    commit=True,
                    operation_id=op_id,
                )
                results.append(
                    AffectedTripBatchItemResult(
                        trip_id=tid,
                        resolved=True,
                        new_status=resolved_resp.effective_status,
                    )
                )
            except HTTPException as exc:
                self.db.rollback()
                msg = str(exc.detail)
                results.append(
                    AffectedTripBatchItemResult(
                        trip_id=tid,
                        resolved=False,
                        message=msg,
                    )
                )

        resolved_count = sum(1 for r in results if r.resolved)
        return AffectedTripBatchResolveResponse(
            operation_id=op_id,
            resolved_count=resolved_count,
            rejected_count=len(results) - resolved_count,
            results=results,
        )
