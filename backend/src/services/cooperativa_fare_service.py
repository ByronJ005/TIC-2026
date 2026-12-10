import json
from decimal import Decimal
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.core.http_status import VALIDATION_ERROR_STATUS

from src.core.pricing import (
    CENT_QUANT,
    ERROR_FARE_NAME_DUPLICATED,
    format_signed_percentage,
    validate_fare_name,
    validate_fare_percentage,
    validate_optional_conditions,
)
from src.models.audit_log import AuditLog
from src.models.pricing import CooperativaFare
from src.models.user import User, UserRole
from src.repositories.cooperativa_fare_repository import CooperativaFareRepository
from src.schemas.pricing_schemas import (
    CooperativaFareCreate,
    CooperativaFareResponse,
    CooperativaFareStatusUpdate,
    CooperativaFareUpdate,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.notification_service import NotificationService
from src.services.trip_guard import TripReservationGuard, get_trip_guard

AUDIT_MODULE_PRICING = "PRECIOS_TARIFAS"


class CooperativaFareService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        notification_service: Optional[NotificationService] = None,
    ):
        self.db = db
        self.repository = CooperativaFareRepository(db)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)
        self.notification_service = notification_service or NotificationService(db)

    @staticmethod
    def _to_response(
        fare: CooperativaFare,
        *,
        cleared_frequencies_count: int = 0,
        cleared_trips_count: int = 0,
    ) -> CooperativaFareResponse:
        pct = Decimal(str(fare.percentage)).quantize(CENT_QUANT)
        signed_dec, formatted = format_signed_percentage(fare.adjustment_type, pct)
        return CooperativaFareResponse(
            id=fare.id,
            cooperativa_id=fare.cooperativa_id,
            name=fare.name,
            adjustment_type=fare.adjustment_type,
            percentage=pct,
            signed_percentage=signed_dec,
            formatted_percentage=formatted,
            requires_verification=bool(fare.requires_verification),
            conditions=fare.conditions,
            is_active=bool(fare.is_active),
            cleared_frequencies_count=cleared_frequencies_count,
            cleared_trips_count=cleared_trips_count,
            created_at=fare.created_at,
            updated_at=fare.updated_at,
        )

    @staticmethod
    def _serialize_fare_snapshot(fare: CooperativaFare) -> str:
        return json.dumps(
            {
                "name": fare.name,
                "adjustment_type": fare.adjustment_type,
                "percentage": f"{Decimal(str(fare.percentage)).quantize(CENT_QUANT):.2f}",
                "requires_verification": bool(fare.requires_verification),
                "conditions": fare.conditions,
                "is_active": bool(fare.is_active),
            }
        )

    def list_fares(self, cooperativa_id: int) -> List[CooperativaFareResponse]:
        fares = self.repository.list_by_cooperativa(cooperativa_id)
        return [self._to_response(f) for f in fares]

    def _load_owned_fare(
        self,
        fare_id: int,
        cooperativa_id: int,
        current_user: User,
        action: str,
    ) -> CooperativaFare:
        fare = self.repository.get_by_id_for_update(fare_id)
        if not fare:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action=action,
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare_id,
                result="REJECTED",
                details="Tarifa no encontrada",
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    reason="Tarifa no encontrada",
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La tarifa especificada no existe",
            )

        if fare.cooperativa_id != cooperativa_id:
            msg = "Recurso de otra cooperativa"
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action=action,
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare_id,
                result="REJECTED",
                details=msg,
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    reason=msg,
                ),
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

        return fare

    def create_fare(
        self,
        cooperativa_id: int,
        data: CooperativaFareCreate,
        current_user: User,
    ) -> CooperativaFareResponse:
        if self.repository.exists_name_in_cooperativa(cooperativa_id, data.name):
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="CREATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                result="REJECTED",
                details=ERROR_FARE_NAME_DUPLICATED,
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    reason=ERROR_FARE_NAME_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_FARE_NAME_DUPLICATED,
            )

        fare = CooperativaFare(
            cooperativa_id=cooperativa_id,
            name=data.name,
            adjustment_type=data.adjustment_type,
            percentage=data.percentage,
            requires_verification=data.requires_verification,
            conditions=data.conditions,
            is_active=True,
        )
        try:
            self.repository.add(fare)
            new_snapshot = self._serialize_fare_snapshot(fare)
            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action="CREATE_COOP_FARE",
                    module=AUDIT_MODULE_PRICING,
                    entity="COOPERATIVA_FARE",
                    entity_id=fare.id,
                    result="SUCCESS",
                    details=f"Tarifa '{fare.name}' creada exitosamente",
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=None,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(fare)
            return self._to_response(fare)
        except IntegrityError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="CREATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                result="REJECTED",
                details=ERROR_FARE_NAME_DUPLICATED,
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    reason=ERROR_FARE_NAME_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_FARE_NAME_DUPLICATED,
            ) from exc
        except SQLAlchemyError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="CREATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                result="ERROR",
                details="Error al crear tarifa específica de cooperativa",
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo registrar la tarifa",
            ) from exc

    def update_fare(
        self,
        cooperativa_id: int,
        fare_id: int,
        data: CooperativaFareUpdate,
        current_user: User,
    ) -> CooperativaFareResponse:
        fare = self._load_owned_fare(fare_id, cooperativa_id, current_user, "UPDATE_COOP_FARE")
        old_snapshot = self._serialize_fare_snapshot(fare)

        if self.repository.exists_name_in_cooperativa(
            cooperativa_id,
            data.name,
            exclude_id=fare.id,
        ):
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="UPDATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare.id,
                result="REJECTED",
                details=ERROR_FARE_NAME_DUPLICATED,
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    reason=ERROR_FARE_NAME_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_FARE_NAME_DUPLICATED,
            )

        try:
            fare.name = data.name
            fare.adjustment_type = data.adjustment_type
            fare.percentage = data.percentage
            fare.requires_verification = data.requires_verification
            fare.conditions = data.conditions
            self.db.flush()

            new_snapshot = self._serialize_fare_snapshot(fare)
            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action="UPDATE_COOP_FARE",
                    module=AUDIT_MODULE_PRICING,
                    entity="COOPERATIVA_FARE",
                    entity_id=fare.id,
                    result="SUCCESS",
                    details=f"Tarifa '{fare.name}' actualizada exitosamente",
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(fare)
            return self._to_response(fare)
        except IntegrityError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="UPDATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare.id,
                result="REJECTED",
                details=ERROR_FARE_NAME_DUPLICATED,
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    reason=ERROR_FARE_NAME_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_FARE_NAME_DUPLICATED,
            ) from exc
        except SQLAlchemyError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="UPDATE_COOP_FARE",
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare.id,
                result="ERROR",
                details="Error al actualizar tarifa específica de cooperativa",
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo actualizar la tarifa",
            ) from exc

    def update_fare_status(
        self,
        cooperativa_id: int,
        fare_id: int,
        data: CooperativaFareStatusUpdate,
        current_user: User,
    ) -> CooperativaFareResponse:
        action = "ACTIVATE_COOP_FARE" if data.is_active else "DEACTIVATE_COOP_FARE"
        fare = self._load_owned_fare(fare_id, cooperativa_id, current_user, action)
        was_active = bool(fare.is_active)
        old_snapshot = self._serialize_fare_snapshot(fare)

        if data.is_active:
            try:
                validate_fare_name(fare.name)
                validate_fare_percentage(fare.adjustment_type, fare.percentage)
                validate_optional_conditions(fare.conditions)
            except ValueError as val_err:
                self.audit_service.record_after_rollback(
                    user_id=current_user.id,
                    action=action,
                    module=AUDIT_MODULE_PRICING,
                    entity="COOPERATIVA_FARE",
                    entity_id=fare.id,
                    result="REJECTED",
                    details=str(val_err),
                    context=AuditContext(
                        user_role=UserRole.ADMIN_COOPERATIVA.value,
                        cooperativa_id=cooperativa_id,
                        old_value=old_snapshot,
                        reason=str(val_err),
                    ),
                )
                raise HTTPException(
                    status_code=VALIDATION_ERROR_STATUS,
                    detail=str(val_err),
                ) from val_err

        try:
            fare.is_active = data.is_active
            self.db.flush()

            cleared_freqs = 0
            cleared_trips = 0
            if was_active and not data.is_active and fare.adjustment_type == "RECARGO":
                from src.core.trips import AUDIT_MODULE_TURNOS, ENTITY_TRIP
                from src.services.trip_service import TripService

                cleared_freqs, cleared_trips = TripService(
                    self.db, trip_guard=self.trip_guard
                ).clear_deactivated_surcharge_fare(fare.id, cooperativa_id)
                if cleared_freqs > 0 or cleared_trips > 0:
                    self.audit_service.record(
                        user_id=current_user.id,
                        action="CLEAR_SURCHARGE_FARE_REFERENCES",
                        module=AUDIT_MODULE_TURNOS,
                        entity=ENTITY_TRIP,
                        entity_id=fare.id,
                        result="SUCCESS",
                        details=(
                            f"Limpieza por desactivación de tarifa RECARGO '{fare.name}': "
                            f"{cleared_freqs} frecuencia(s) y {cleared_trips} turno(s) futuro(s) pasaron a precio general"
                        ),
                        context=AuditContext(
                            user_role=UserRole.ADMIN_COOPERATIVA.value,
                            cooperativa_id=cooperativa_id,
                        ),
                    )

            new_snapshot = self._serialize_fare_snapshot(fare)
            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action=action,
                    module=AUDIT_MODULE_PRICING,
                    entity="COOPERATIVA_FARE",
                    entity_id=fare.id,
                    result="SUCCESS",
                    details=(
                        f"Tarifa '{fare.name}' {'activada' if data.is_active else 'desactivada'} exitosamente"
                        + (
                            f" ({cleared_freqs} frecuencias y {cleared_trips} turnos quedaron sin recargo)"
                            if (cleared_freqs > 0 or cleared_trips > 0)
                            else ""
                        )
                    ),
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(fare)

            # Documented link for future Reservations module (CA-126):
            # When deactivating an active cooperative fare, notify passengers with future
            # active reservations associated with that fare without cancelling reservations.
            if was_active and not data.is_active:
                affected_passenger_ids = self.trip_guard.get_affected_passengers_for_fare(fare.id)
                if affected_passenger_ids:
                    self.notification_service.notify_users(
                        user_ids=affected_passenger_ids,
                        title="Tarifa desactivada en reserva futura",
                        message=(
                            f"La tarifa '{fare.name}' fue desactivada para nuevas reservas. "
                            f"Su reserva futura existente se mantiene vigente."
                        ),
                    )

            return self._to_response(
                fare,
                cleared_frequencies_count=cleared_freqs,
                cleared_trips_count=cleared_trips,
            )
        except SQLAlchemyError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action=action,
                module=AUDIT_MODULE_PRICING,
                entity="COOPERATIVA_FARE",
                entity_id=fare.id,
                result="ERROR",
                details="Error al cambiar estado de tarifa de cooperativa",
                context=AuditContext(
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo cambiar el estado de la tarifa",
            ) from exc
