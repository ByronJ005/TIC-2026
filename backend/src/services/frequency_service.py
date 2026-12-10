from datetime import datetime
import json
from typing import Callable, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.core.datetime_utils import ecuador_today, utc_now
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ENTITY_FREQUENCY,
    FrequencyStatus,
    estimate_daily_departures,
    format_hhmm,
    mask_to_weekdays,
    validate_frequency_validity,
    weekdays_to_mask,
)
from src.models.trip import Frequency
from src.models.user import User, UserRole
from src.repositories.frequency_repository import FrequencyRepository
from src.schemas.frequency_schemas import (
    FrequencyCreate,
    FrequencyListResponse,
    FrequencyResponse,
    FrequencyStatusUpdate,
    FrequencyUpdate,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.trip_eligibility import (
    ERROR_OTHER_COOPERATIVA,
    evaluate_route_for_cooperativa,
    evaluate_surcharge_fare_for_cooperativa,
)

ERROR_FREQUENCY_NOT_FOUND = "La frecuencia especificada no existe"
ERROR_FREQUENCY_DUPLICATED = (
    "Ya existe una frecuencia activa idéntica para esta ruta en su cooperativa"
)
ERROR_FREQUENCY_ROUTE_LOCKED = (
    "No se puede cambiar la ruta de una frecuencia que ya generó turnos"
)
ERROR_INTERNAL_FREQUENCY = "No se pudo completar la operación sobre la frecuencia"


class FrequencyService:
    def __init__(
        self,
        db: Session,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.repo = FrequencyRepository(db)
        self.audit_service = AuditService(db)
        self._now_provider = now_provider or utc_now

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _resolve_role(user: User) -> str:
        roles = {r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])}
        if UserRole.ADMIN_COOPERATIVA.value in roles:
            return UserRole.ADMIN_COOPERATIVA.value
        return sorted(roles)[0] if roles else "UNKNOWN"

    @staticmethod
    def _serialize_snapshot(freq: Frequency) -> str:
        return json.dumps(
            {
                "route_id": freq.route_id,
                "mode": freq.mode,
                "departure_time": format_hhmm(freq.departure_time),
                "start_time": format_hhmm(freq.start_time),
                "end_time": format_hhmm(freq.end_time),
                "interval_minutes": freq.interval_minutes,
                "weekdays": mask_to_weekdays(freq.weekdays_mask),
                "valid_from": freq.valid_from.isoformat(),
                "valid_until": freq.valid_until.isoformat() if freq.valid_until else None,
                "service_category": freq.service_category,
                "surcharge_fare_id": freq.surcharge_fare_id,
                "is_active": bool(freq.is_active),
            },
            ensure_ascii=False,
        )

    def _to_response(
        self,
        freq: Frequency,
        *,
        route_locked: Optional[bool] = None,
    ) -> FrequencyResponse:
        locked = (
            route_locked
            if route_locked is not None
            else self.repo.has_generated_trips(freq.id)
        )
        route = freq.route
        fare = freq.surcharge_fare
        daily_count = estimate_daily_departures(
            freq.mode,
            freq.start_time,
            freq.end_time,
            freq.interval_minutes,
        )
        return FrequencyResponse(
            id=freq.id,
            cooperativa_id=freq.cooperativa_id,
            route_id=freq.route_id,
            route_name=route.name if route else None,
            origin_name=route.origin.name if route and route.origin else None,
            destination_name=route.destination.name if route and route.destination else None,
            mode=freq.mode,
            departure_time=format_hhmm(freq.departure_time),
            start_time=format_hhmm(freq.start_time),
            end_time=format_hhmm(freq.end_time),
            interval_minutes=freq.interval_minutes,
            weekdays=mask_to_weekdays(freq.weekdays_mask),
            valid_from=freq.valid_from,
            valid_until=freq.valid_until,
            service_category=freq.service_category,
            surcharge_fare_id=freq.surcharge_fare_id,
            surcharge_fare_name=fare.name if fare else None,
            surcharge_percentage=fare.percentage if fare else None,
            is_active=bool(freq.is_active),
            status=(
                FrequencyStatus.ACTIVA.value
                if freq.is_active
                else FrequencyStatus.INACTIVA.value
            ),
            estimated_daily_departures=daily_count,
            route_locked=locked,
            created_at=freq.created_at,
            updated_at=freq.updated_at,
        )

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
            entity=ENTITY_FREQUENCY,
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

    def _ensure_own_frequency(
        self,
        frequency_id: int,
        current_user: User,
        action: str,
    ) -> Frequency:
        freq = self.repo.get_by_id(frequency_id)
        if freq is None:
            self._reject(
                current_user,
                action,
                ERROR_FREQUENCY_NOT_FOUND,
                entity_id=frequency_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if freq.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                action,
                ERROR_OTHER_COOPERATIVA,
                entity_id=frequency_id,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return freq

    def list_frequencies(
        self,
        current_user: User,
        *,
        route_id: Optional[int] = None,
        mode: Optional[str] = None,
        service_category: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> FrequencyListResponse:
        is_active: Optional[bool] = None
        if status_filter == FrequencyStatus.ACTIVA.value:
            is_active = True
        elif status_filter == FrequencyStatus.INACTIVA.value:
            is_active = False

        items = self.repo.list_by_cooperativa(
            current_user.cooperativa_id,
            route_id=route_id,
            mode=mode,
            service_category=service_category,
            is_active=is_active,
        )
        locked_ids = self.repo.get_generated_trip_frequency_ids([f.id for f in items])
        coop_active = (
            bool(current_user.cooperativa.is_active)
            if getattr(current_user, "cooperativa", None) is not None
            else True
        )
        return FrequencyListResponse(
            items=[
                self._to_response(f, route_locked=(f.id in locked_ids))
                for f in items
            ],
            total=len(items),
            cooperativa_is_active=coop_active,
        )

    def get_frequency(self, frequency_id: int, current_user: User) -> FrequencyResponse:
        freq = self._ensure_own_frequency(frequency_id, current_user, "GET_FREQUENCY")
        return self._to_response(freq)

    def create_frequency(
        self,
        data: FrequencyCreate,
        current_user: User,
    ) -> FrequencyResponse:
        coop_id = current_user.cooperativa_id
        today_ec = ecuador_today(self._now())
        try:
            validate_frequency_validity(
                data.valid_from,
                data.valid_until,
                is_create=True,
                today_ecuador=today_ec,
            )
        except ValueError as exc:
            self._reject(current_user, "CREATE_FREQUENCY", str(exc))

        route_check = evaluate_route_for_cooperativa(self.db, coop_id, data.route_id)
        if not route_check.eligible:
            self._reject(
                current_user,
                "CREATE_FREQUENCY",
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
                "CREATE_FREQUENCY",
                fare_check.message or "Tarifa no elegible",
                status_code=(
                    status.HTTP_403_FORBIDDEN
                    if fare_check.is_forbidden
                    else VALIDATION_ERROR_STATUS
                ),
            )

        mask = weekdays_to_mask(data.weekdays)
        if self.repo.exists_identical_active(
            cooperativa_id=coop_id,
            route_id=data.route_id,
            mode=data.mode,
            departure_time=data.departure_time,
            start_time=data.start_time,
            end_time=data.end_time,
            interval_minutes=data.interval_minutes,
            weekdays_mask=mask,
            service_category=data.service_category,
        ):
            self._reject(current_user, "CREATE_FREQUENCY", ERROR_FREQUENCY_DUPLICATED)

        try:
            freq = Frequency(
                cooperativa_id=coop_id,
                route_id=data.route_id,
                mode=data.mode,
                departure_time=data.departure_time,
                start_time=data.start_time,
                end_time=data.end_time,
                interval_minutes=data.interval_minutes,
                weekdays_mask=mask,
                valid_from=data.valid_from,
                valid_until=data.valid_until,
                service_category=data.service_category,
                surcharge_fare_id=data.surcharge_fare_id,
                is_active=True,
            )
            self.repo.create(freq)
            new_snap = self._serialize_snapshot(freq)
            self.audit_service.record(
                user_id=current_user.id,
                action="CREATE_FREQUENCY",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_FREQUENCY,
                entity_id=freq.id,
                result="SUCCESS",
                details="Frecuencia registrada exitosamente",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    new_value=new_snap,
                ),
            )
            self.db.commit()
            self.db.refresh(freq)
            return self._to_response(freq, route_locked=False)
        except IntegrityError:
            self._reject(current_user, "CREATE_FREQUENCY", ERROR_FREQUENCY_DUPLICATED)
        except SQLAlchemyError:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="CREATE_FREQUENCY",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_FREQUENCY,
                result="ERROR",
                details=ERROR_INTERNAL_FREQUENCY,
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_FREQUENCY,
            )

    def update_frequency(
        self,
        frequency_id: int,
        data: FrequencyUpdate,
        current_user: User,
    ) -> FrequencyResponse:
        freq = self._ensure_own_frequency(frequency_id, current_user, "UPDATE_FREQUENCY")
        coop_id = current_user.cooperativa_id
        route_locked = self.repo.has_generated_trips(freq.id)

        if route_locked and data.route_id != freq.route_id:
            self._reject(
                current_user,
                "UPDATE_FREQUENCY",
                ERROR_FREQUENCY_ROUTE_LOCKED,
                entity_id=freq.id,
            )

        route_check = evaluate_route_for_cooperativa(self.db, coop_id, data.route_id)
        if not route_check.eligible:
            self._reject(
                current_user,
                "UPDATE_FREQUENCY",
                route_check.message or "Ruta no elegible",
                entity_id=freq.id,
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
                "UPDATE_FREQUENCY",
                fare_check.message or "Tarifa no elegible",
                entity_id=freq.id,
                status_code=(
                    status.HTTP_403_FORBIDDEN
                    if fare_check.is_forbidden
                    else VALIDATION_ERROR_STATUS
                ),
            )

        mask = weekdays_to_mask(data.weekdays)
        if freq.is_active and self.repo.exists_identical_active(
            cooperativa_id=coop_id,
            route_id=data.route_id,
            mode=data.mode,
            departure_time=data.departure_time,
            start_time=data.start_time,
            end_time=data.end_time,
            interval_minutes=data.interval_minutes,
            weekdays_mask=mask,
            service_category=data.service_category,
            exclude_id=freq.id,
        ):
            self._reject(
                current_user,
                "UPDATE_FREQUENCY",
                ERROR_FREQUENCY_DUPLICATED,
                entity_id=freq.id,
            )

        old_snap = self._serialize_snapshot(freq)
        try:
            freq.route_id = data.route_id
            freq.mode = data.mode
            freq.departure_time = data.departure_time
            freq.start_time = data.start_time
            freq.end_time = data.end_time
            freq.interval_minutes = data.interval_minutes
            freq.weekdays_mask = mask
            freq.valid_from = data.valid_from
            freq.valid_until = data.valid_until
            freq.service_category = data.service_category
            freq.surcharge_fare_id = data.surcharge_fare_id
            self.db.flush()

            new_snap = self._serialize_snapshot(freq)
            self.audit_service.record(
                user_id=current_user.id,
                action="UPDATE_FREQUENCY",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_FREQUENCY,
                entity_id=freq.id,
                result="SUCCESS",
                details="Frecuencia actualizada exitosamente",
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                    old_value=old_snap,
                    new_value=new_snap,
                ),
            )
            self.db.commit()
            self.db.refresh(freq)
            return self._to_response(freq, route_locked=route_locked)
        except IntegrityError:
            self._reject(
                current_user,
                "UPDATE_FREQUENCY",
                ERROR_FREQUENCY_DUPLICATED,
                entity_id=freq.id,
            )
        except SQLAlchemyError:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="UPDATE_FREQUENCY",
                module=AUDIT_MODULE_TURNOS,
                entity=ENTITY_FREQUENCY,
                entity_id=frequency_id,
                result="ERROR",
                details=ERROR_INTERNAL_FREQUENCY,
                context=AuditContext(
                    user_role=self._resolve_role(current_user),
                    cooperativa_id=coop_id,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_FREQUENCY,
            )

    def change_frequency_status(
        self,
        frequency_id: int,
        data: FrequencyStatusUpdate,
        current_user: User,
    ) -> FrequencyResponse:
        freq = self._ensure_own_frequency(
            frequency_id, current_user, "CHANGE_FREQUENCY_STATUS"
        )
        coop_id = current_user.cooperativa_id
        action_name = "ACTIVATE_FREQUENCY" if data.is_active else "DEACTIVATE_FREQUENCY"

        if data.is_active and not freq.is_active:
            route_check = evaluate_route_for_cooperativa(self.db, coop_id, freq.route_id)
            if not route_check.eligible:
                self._reject(
                    current_user,
                    action_name,
                    route_check.message or "Ruta no elegible",
                    entity_id=freq.id,
                    status_code=(
                        status.HTTP_403_FORBIDDEN
                        if route_check.is_forbidden
                        else VALIDATION_ERROR_STATUS
                    ),
                )
            fare_check = evaluate_surcharge_fare_for_cooperativa(
                self.db,
                coop_id,
                freq.surcharge_fare_id,
                service_category=freq.service_category,
            )
            if not fare_check.eligible:
                self._reject(
                    current_user,
                    action_name,
                    fare_check.message or "Tarifa no elegible",
                    entity_id=freq.id,
                )
            if self.repo.exists_identical_active(
                cooperativa_id=coop_id,
                route_id=freq.route_id,
                mode=freq.mode,
                departure_time=freq.departure_time,
                start_time=freq.start_time,
                end_time=freq.end_time,
                interval_minutes=freq.interval_minutes,
                weekdays_mask=freq.weekdays_mask,
                service_category=freq.service_category,
                exclude_id=freq.id,
            ):
                self._reject(
                    current_user,
                    action_name,
                    ERROR_FREQUENCY_DUPLICATED,
                    entity_id=freq.id,
                )

        old_snap = self._serialize_snapshot(freq)
        freq.is_active = data.is_active
        self.db.flush()
        new_snap = self._serialize_snapshot(freq)

        self.audit_service.record(
            user_id=current_user.id,
            action=action_name,
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_FREQUENCY,
            entity_id=freq.id,
            result="SUCCESS",
            details=(
                "Frecuencia activada exitosamente"
                if data.is_active
                else "Frecuencia desactivada exitosamente"
            ),
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )
        self.db.commit()
        self.db.refresh(freq)
        return self._to_response(freq)
