from datetime import datetime
from typing import Callable, List, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.datetime_utils import as_utc, utc_now
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    AutoCancelReason,
    ENTITY_TRIP,
    SYSTEM_ACTOR_NAME,
    TripStatus,
    compute_effective_status,
)
from src.models.trip import Trip
from src.models.user import User, UserRole
from src.repositories.trip_repository import TripRepository
from src.schemas.trip_schemas import (
    TripBatchCancelItemResult,
    TripBatchCancelRequest,
    TripBatchCancelResponse,
    TripCancelRequest,
    TripResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.notification_service import NotificationService
from src.services.trip_eligibility import ERROR_OTHER_COOPERATIVA
from src.services.trip_guard import TripReservationGuard, get_trip_guard
from src.services.trip_serializer import serialize_trip_snapshot, to_trip_response

ERROR_TRIP_NOT_FOUND = "El turno especificado no existe"
ERROR_CANNOT_CANCEL_IN_PROGRESS = (
    "No se puede cancelar un turno en curso; debe registrar una interrupción o ejecutar la baja de emergencia"
)
ERROR_CANNOT_CANCEL_FINAL_OR_EXPIRED = (
    "No se puede cancelar un turno finalizado, interrumpido o ya cancelado/vencido"
)


class TripLifecycleService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        notification_service: Optional[NotificationService] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.repo = TripRepository(db)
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

    def _break_pair_if_linked(self, trip: Trip) -> None:
        if trip.paired_trip_id is not None:
            paired = self.repo.get_by_id(trip.paired_trip_id)
            if paired is not None:
                paired.paired_trip_id = None
            trip.paired_trip_id = None

    def _validate_cancellable(self, trip: Trip, now: datetime) -> Optional[str]:
        eff = compute_effective_status(trip, now)
        if eff == TripStatus.EN_CURSO.value:
            return ERROR_CANNOT_CANCEL_IN_PROGRESS
        if eff not in (
            TripStatus.PENDIENTE_BUS.value,
            TripStatus.PROGRAMADO.value,
            TripStatus.PENDIENTE_REPROGRAMACION.value,
        ):
            return ERROR_CANNOT_CANCEL_FINAL_OR_EXPIRED
        return None

    def _execute_cancel(
        self,
        trip: Trip,
        reason: str,
        current_user: User,
        now: datetime,
        *,
        action: str = "CANCEL_TRIP",
        operation_id: Optional[str] = None,
    ) -> List[int]:
        old_snap = serialize_trip_snapshot(trip, now)
        self._break_pair_if_linked(trip)
        trip.status = TripStatus.CANCELADO.value
        trip.cancel_reason = reason
        trip.affected_cause = None
        self.db.flush()
        new_snap = serialize_trip_snapshot(trip, now)

        self.audit_service.record(
            user_id=current_user.id,
            action=action,
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            entity_id=trip.id,
            result="SUCCESS",
            details=f"Turno #{trip.id} cancelado",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=current_user.cooperativa_id,
                operation_id=operation_id,
                reason=reason,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )

        passengers_fn = getattr(
            self.trip_guard, "get_affected_passengers_for_trip", None
        )
        return list(passengers_fn(trip.id)) if callable(passengers_fn) else []

    def cancel_trip(
        self,
        trip_id: int,
        data: TripCancelRequest,
        current_user: User,
        *,
        commit: bool = True,
        operation_id: Optional[str] = None,
    ) -> TripResponse:
        ref_now = self._now()
        trip = self.repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                "CANCEL_TRIP",
                ERROR_TRIP_NOT_FOUND,
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
                operation_id=operation_id,
            )
        assert trip is not None
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                "CANCEL_TRIP",
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip.id,
                status_code=status.HTTP_403_FORBIDDEN,
                operation_id=operation_id,
            )

        err = self._validate_cancellable(trip, ref_now)
        if err is not None:
            self._reject(
                current_user,
                "CANCEL_TRIP",
                err,
                entity_id=trip.id,
                operation_id=operation_id,
            )

        affected_passengers = self._execute_cancel(
            trip,
            data.reason,
            current_user,
            ref_now,
            operation_id=operation_id,
        )
        if commit:
            self.db.commit()
            self.db.refresh(trip)

        if affected_passengers:
            route_name = trip.route.name if trip.route else f"#{trip.route_id}"
            self.notification_service.notify_users(
                user_ids=affected_passengers,
                title="Turno cancelado",
                message=f"Su turno en la ruta {route_name} fue cancelado. Motivo: {data.reason}",
            )
            if commit:
                self.db.commit()

        return to_trip_response(trip, now=ref_now, trip_guard=self.trip_guard)

    def cancel_trips_batch(
        self,
        data: TripBatchCancelRequest,
        current_user: User,
    ) -> TripBatchCancelResponse:
        ref_now = self._now()
        coop_id = current_user.cooperativa_id
        op_id = uuid4().hex

        loaded: List[Trip] = []
        for tid in data.trip_ids:
            t = self.repo.get_by_id(tid)
            if t is None:
                self._reject(
                    current_user,
                    "CANCEL_TRIP_BATCH",
                    f"El turno #{tid} no existe",
                    status_code=status.HTTP_404_NOT_FOUND,
                    operation_id=op_id,
                )
            assert t is not None
            if t.cooperativa_id != coop_id:
                self._reject(
                    current_user,
                    "CANCEL_TRIP_BATCH",
                    ERROR_OTHER_COOPERATIVA,
                    status_code=status.HTTP_403_FORBIDDEN,
                    operation_id=op_id,
                )
            loaded.append(t)

        results: List[TripBatchCancelItemResult] = []
        passengers_to_notify: List[int] = []

        for t in loaded:
            err = self._validate_cancellable(t, ref_now)
            if err is not None:
                results.append(
                    TripBatchCancelItemResult(
                        trip_id=t.id,
                        cancelled=False,
                        message=err,
                    )
                )
                self.audit_service.record(
                    user_id=current_user.id,
                    action="CANCEL_TRIP_BATCH",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_TRIP,
                    entity_id=t.id,
                    result="REJECTED",
                    details=err,
                    context=AuditContext(
                        user_role=self._resolve_role(current_user),
                        cooperativa_id=coop_id,
                        operation_id=op_id,
                        reason=err,
                    ),
                )
                continue

            affected = self._execute_cancel(
                t,
                data.reason,
                current_user,
                ref_now,
                action="CANCEL_TRIP_BATCH",
                operation_id=op_id,
            )
            passengers_to_notify.extend(affected)
            results.append(
                TripBatchCancelItemResult(
                    trip_id=t.id,
                    cancelled=True,
                )
            )

        self.db.commit()

        if passengers_to_notify:
            self.notification_service.notify_users(
                user_ids=list(set(passengers_to_notify)),
                title="Turno cancelado",
                message=f"Uno o más turnos con reserva fueron cancelados. Motivo: {data.reason}",
            )
            self.db.commit()

        cancelled_count = sum(1 for r in results if r.cancelled)
        return TripBatchCancelResponse(
            operation_id=op_id,
            cancelled_count=cancelled_count,
            rejected_count=len(results) - cancelled_count,
            results=results,
        )

    def expire_overdue_pending_trips(self) -> int:
        """
        Idempotent periodic service (RN-21.1):
        Persists overdue PENDIENTE_BUS (SIN_BUS_ASIGNADO) and PENDIENTE_REPROGRAMACION
        (VENCIDO_SIN_REPROGRAMAR) trips as CANCELADO with actor SISTEMA and notifies
        affected passengers via TripReservationGuard.
        """
        ref_now = as_utc(self._now())
        assert ref_now is not None

        overdue_trips = (
            self.db.query(Trip)
            .filter(
                Trip.status.in_(
                    [
                        TripStatus.PENDIENTE_BUS.value,
                        TripStatus.PENDIENTE_REPROGRAMACION.value,
                    ]
                ),
                Trip.departure_at <= ref_now,
            )
            .with_for_update(skip_locked=True)
            .all()
        )

        if not overdue_trips:
            return 0

        passengers_fn = getattr(
            self.trip_guard, "get_affected_passengers_for_trip", None
        )
        expired_count = 0

        for trip in overdue_trips:
            # Double-check stored status for strict idempotency
            if trip.status not in (
                TripStatus.PENDIENTE_BUS.value,
                TripStatus.PENDIENTE_REPROGRAMACION.value,
            ):
                continue

            auto_reason = (
                AutoCancelReason.SIN_BUS_ASIGNADO.value
                if trip.status == TripStatus.PENDIENTE_BUS.value
                else AutoCancelReason.VENCIDO_SIN_REPROGRAMAR.value
            )
            old_snap = serialize_trip_snapshot(trip, ref_now)
            self._break_pair_if_linked(trip)
            trip.status = TripStatus.CANCELADO.value
            trip.cancel_reason = auto_reason
            trip.affected_cause = None
            self.db.flush()
            new_snap = serialize_trip_snapshot(trip, ref_now)

            self.audit_service.record(
                user_id=None,
                action="EXPIRE_PENDING_TRIP",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_TRIP,
                entity_id=trip.id,
                result="SUCCESS",
                details=f"Turno #{trip.id} expirado automáticamente por {SYSTEM_ACTOR_NAME} ({auto_reason})",
                context=AuditContext(
                    user_role=SYSTEM_ACTOR_NAME,
                    cooperativa_id=trip.cooperativa_id,
                    reason=auto_reason,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )

            if callable(passengers_fn):
                affected_ids = list(passengers_fn(trip.id))
                if affected_ids:
                    route_name = trip.route.name if trip.route else f"#{trip.route_id}"
                    self.notification_service.notify_users(
                        user_ids=affected_ids,
                        title="Turno cancelado por vencimiento",
                        message=f"Su turno en la ruta {route_name} fue cancelado automáticamente ({auto_reason}).",
                    )

            expired_count += 1

        self.db.commit()
        return expired_count
