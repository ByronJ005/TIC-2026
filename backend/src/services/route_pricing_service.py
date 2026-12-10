import hashlib
import json
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Literal, Optional
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.core.datetime_utils import utc_now
from src.core.http_status import VALIDATION_ERROR_STATUS

from src.core.pricing import (
    CENT_QUANT,
    ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
    ERROR_ADJUSTMENT_OUT_OF_RANGE,
    ERROR_ADJUSTMENT_PREVIEW_STALE,
    ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
    ERROR_NO_ELIGIBLE_ROUTES_FOR_ROLLBACK,
    ERROR_NO_REVERSIBLE_ADJUSTMENT,
    ERROR_PRICE_OUT_OF_RANGE,
    ERROR_ROLLBACK_ALREADY_PROCESSED,
    ERROR_ROLLBACK_PREVIEW_STALE,
    PRICE_MAX,
    calculate_adjusted_price,
)
from src.models.pricing import PriceAdjustmentOperation, RoutePriceHistory
from src.models.route import CooperativaGeneralRoute, Route
from src.models.user import User, UserRole
from src.repositories.cooperativa_repository import CooperativaRepository
from src.repositories.route_price_repository import RoutePriceRepository
from src.schemas.pricing_schemas import (
    AdjustmentConfirmRequest,
    AdjustmentConfirmResponse,
    AdjustmentPreviewRequest,
    AdjustmentPreviewResponse,
    AdjustmentPreviewRow,
    CooperativaPricingContextResponse,
    CooperativaSpecificPricesGroupResponse,
    LastReversibleOperationResponse,
    OmittedRouteInfo,
    PriceFixedRequest,
    PriceHistoryItemResponse,
    PriceHistoryResponse,
    RollbackConfirmRequest,
    RollbackConfirmResponse,
    RollbackPreviewResponse,
    RollbackPreviewRow,
    RoutePriceItemResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.notification_service import NotificationService
from src.services.trip_guard import TripReservationGuard, get_trip_guard

AUDIT_MODULE_PRICING = "PRECIOS_TARIFAS"


@dataclass(frozen=True)
class PricingScope:
    scope_type: Literal["GENERAL", "COOPERATIVA"]
    cooperativa_id: Optional[int] = None


class RoutePricingService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
        notification_service: Optional[NotificationService] = None,
    ):
        self.db = db
        self.repository = RoutePriceRepository(db)
        self.cooperativa_repo = CooperativaRepository(db)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)
        self.notification_service = notification_service or NotificationService(db)

    @staticmethod
    def _resolve_audit_role(user: User, scope: PricingScope) -> str:
        user_roles = {
            r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])
        }
        if scope.scope_type == "GENERAL" and UserRole.ADMIN_GENERAL.value in user_roles:
            return UserRole.ADMIN_GENERAL.value
        if UserRole.ADMIN_COOPERATIVA.value in user_roles:
            return UserRole.ADMIN_COOPERATIVA.value
        return sorted(user_roles)[0] if user_roles else "UNKNOWN"

    @staticmethod
    def _to_price_item(
        route: Route,
        adoption: Optional[CooperativaGeneralRoute] = None,
    ) -> RoutePriceItemResponse:
        current = (
            Decimal(str(route.current_price)).quantize(CENT_QUANT)
            if route.current_price is not None
            else None
        )
        return RoutePriceItemResponse(
            id=route.id,
            cooperativa_id=route.cooperativa_id,
            origin_id=route.origin_id,
            destination_id=route.destination_id,
            origin_name=route.origin.name if route.origin else None,
            destination_name=route.destination.name if route.destination else None,
            name=route.name,
            distance_km=Decimal(str(route.distance_km)),
            estimated_time_minutes=route.estimated_time_minutes,
            current_price=current,
            is_active=route.is_active,
            adoption_id=adoption.id if adoption else None,
            adoption_is_active=adoption.is_active if adoption else None,
            updated_at=route.updated_at,
        )

    @staticmethod
    def _compute_preview_version(percentage: Decimal, routes: List[Route]) -> str:
        ordered = sorted(routes, key=lambda r: r.id)
        parts = [f"pct={percentage.quantize(CENT_QUANT):.2f}"]
        for route in ordered:
            price_token = (
                f"{Decimal(str(route.current_price)).quantize(CENT_QUANT):.2f}"
                if route.current_price is not None
                else "NULL"
            )
            coop_active_token = (
                "1"
                if (
                    route.cooperativa_id is None
                    or (route.cooperativa is not None and bool(route.cooperativa.is_active))
                )
                else "0"
            )
            parts.append(
                f"{route.id}:{int(bool(route.is_active))}:{coop_active_token}:{price_token}"
            )
        payload = "|".join(parts)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get_cooperativa_context(self, cooperativa_id: int) -> CooperativaPricingContextResponse:
        coop = self.cooperativa_repo.get_by_id(cooperativa_id)
        if not coop:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cooperativa no encontrada",
            )
        return CooperativaPricingContextResponse(
            cooperativa_id=coop.id,
            cooperativa_name=coop.name,
            cooperativa_is_active=bool(coop.is_active),
        )

    def list_routes_for_scope(
        self,
        scope: PricingScope,
        origin_id: Optional[int] = None,
        destination_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        has_price: Optional[bool] = None,
    ) -> List[RoutePriceItemResponse]:
        routes = self.repository.list_routes_by_scope(
            cooperativa_id=scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None,
            origin_id=origin_id,
            destination_id=destination_id,
            is_active=is_active,
            has_price=has_price,
        )
        return [self._to_price_item(r) for r in routes]

    def list_adopted_general_routes(self, cooperativa_id: int) -> List[RoutePriceItemResponse]:
        adoptions = self.repository.list_adopted_general_routes(cooperativa_id)
        return [self._to_price_item(a.route, adoption=a) for a in adoptions if a.route]

    def list_specific_routes_supervision(self) -> List[CooperativaSpecificPricesGroupResponse]:
        grouped = self.repository.list_specific_routes_grouped_by_cooperativa()
        return [
            CooperativaSpecificPricesGroupResponse(
                cooperativa_id=coop.id,
                cooperativa_name=coop.name,
                cooperativa_is_active=bool(coop.is_active),
                routes=[self._to_price_item(r) for r in routes],
            )
            for coop, routes in grouped
        ]

    def _verify_route_write_ownership(
        self,
        route: Optional[Route],
        route_id: int,
        scope: PricingScope,
        current_user: User,
        reason: Optional[str],
    ) -> Route:
        audit_role = self._resolve_audit_role(current_user, scope)
        if not route:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="SET_FIXED_PRICE",
                module=AUDIT_MODULE_PRICING,
                entity="ROUTE_PRICE",
                entity_id=route_id,
                result="REJECTED",
                details="Ruta no encontrada",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    reason=reason or "Ruta no encontrada",
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La ruta especificada no existe",
            )

        if scope.scope_type == "GENERAL" and route.cooperativa_id is not None:
            msg = "No autorizado para modificar el precio de una ruta específica de cooperativa"
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="SET_FIXED_PRICE",
                module=AUDIT_MODULE_PRICING,
                entity="ROUTE_PRICE",
                entity_id=route.id,
                result="REJECTED",
                details=msg,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=route.cooperativa_id,
                    reason=msg,
                ),
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

        if scope.scope_type == "COOPERATIVA":
            if route.cooperativa_id is None:
                msg = "No se puede modificar el precio de una ruta general adoptada"
                self.audit_service.record_after_rollback(
                    user_id=current_user.id,
                    action="SET_FIXED_PRICE",
                    module=AUDIT_MODULE_PRICING,
                    entity="ROUTE_PRICE",
                    entity_id=route.id,
                    result="REJECTED",
                    details=msg,
                    context=AuditContext(
                        user_role=audit_role,
                        cooperativa_id=scope.cooperativa_id,
                        reason=msg,
                    ),
                )
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

            if route.cooperativa_id != scope.cooperativa_id:
                msg = "Recurso de otra cooperativa"
                self.audit_service.record_after_rollback(
                    user_id=current_user.id,
                    action="SET_FIXED_PRICE",
                    module=AUDIT_MODULE_PRICING,
                    entity="ROUTE_PRICE",
                    entity_id=route.id,
                    result="REJECTED",
                    details=msg,
                    context=AuditContext(
                        user_role=audit_role,
                        cooperativa_id=scope.cooperativa_id,
                        reason=msg,
                    ),
                )
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

        return route

    def set_fixed_price(
        self,
        scope: PricingScope,
        route_id: int,
        data: PriceFixedRequest,
        current_user: User,
    ) -> RoutePriceItemResponse:
        route = self.repository.get_route_for_update(route_id)
        route = self._verify_route_write_ownership(route, route_id, scope, current_user, data.reason)
        audit_role = self._resolve_audit_role(current_user, scope)

        previous_price = (
            Decimal(str(route.current_price)).quantize(CENT_QUANT)
            if route.current_price is not None
            else None
        )
        new_price = data.price.quantize(CENT_QUANT)
        old_val_str = json.dumps({"price": f"{previous_price:.2f}" if previous_price is not None else None})
        new_val_str = json.dumps({"price": f"{new_price:.2f}"})

        if previous_price is not None and previous_price == new_price:
            self.audit_service.record(
                user_id=current_user.id,
                action="SET_FIXED_PRICE",
                module=AUDIT_MODULE_PRICING,
                entity="ROUTE_PRICE",
                entity_id=route.id,
                result="SUCCESS",
                details="Precio fijo confirmado sin cambio respecto al valor actual",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    old_value=old_val_str,
                    new_value=new_val_str,
                    reason=data.reason,
                ),
            )
            return self._to_price_item(route)

        try:
            route.current_price = new_price
            self.repository.add_history(
                RoutePriceHistory(
                    route_id=route.id,
                    previous_price=previous_price,
                    new_price=new_price,
                    change_type="FIJO",
                    percentage=None,
                    reason=data.reason,
                    operation_id=None,
                    changed_by_user_id=current_user.id,
                )
            )
            self.db.add(
                self._build_inline_audit(
                    user_id=current_user.id,
                    action="SET_FIXED_PRICE",
                    entity="ROUTE_PRICE",
                    entity_id=route.id,
                    result="SUCCESS",
                    details=f"Precio fijo actualizado para ruta {route.name}",
                    context=AuditContext(
                        user_role=audit_role,
                        cooperativa_id=scope.cooperativa_id,
                        old_value=old_val_str,
                        new_value=new_val_str,
                        reason=data.reason,
                    ),
                )
            )
            self.db.commit()
            self.db.refresh(route)

            # Documented link for future Reservations module (CA-113):
            # Notify only passengers with future active reservations on this route.
            affected_passenger_ids = self.trip_guard.get_affected_passengers_for_routes([route.id])
            if affected_passenger_ids:
                self.notification_service.notify_users(
                    user_ids=affected_passenger_ids,
                    title="Actualización de precio en ruta reservada",
                    message=(
                        f"El precio de la ruta '{route.name}' se actualizó a "
                        f"${new_price:.2f}. Consulte el detalle de su reserva futura."
                    ),
                )

            return self._to_price_item(route)
        except SQLAlchemyError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="SET_FIXED_PRICE",
                module=AUDIT_MODULE_PRICING,
                entity="ROUTE_PRICE",
                entity_id=route.id,
                result="ERROR",
                details="Error de base de datos al actualizar precio fijo",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    old_value=old_val_str,
                    new_value=new_val_str,
                    reason=data.reason,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo actualizar el precio de la ruta",
            ) from exc

    @staticmethod
    def _build_inline_audit(
        user_id: int,
        action: str,
        entity: str,
        entity_id: Optional[int],
        result: str,
        details: str,
        context: AuditContext,
    ):
        from src.models.audit_log import AuditLog

        return AuditLog(
            user_id=user_id,
            action=action,
            module=AUDIT_MODULE_PRICING,
            entity=entity,
            entity_id=entity_id,
            result=result,
            details=details,
            user_role=context.user_role,
            cooperativa_id=context.cooperativa_id,
            operation_id=context.operation_id,
            old_value=context.old_value,
            new_value=context.new_value,
            reason=context.reason,
        )

    def _evaluate_scope_routes(
        self,
        all_routes: List[Route],
        percentage: Decimal,
    ):
        rows: List[AdjustmentPreviewRow] = []
        omitted: List[OmittedRouteInfo] = []
        omitted_without_price = 0
        omitted_inactive = 0
        omitted_inactive_coop = 0
        changed_count = 0
        unchanged_count = 0
        out_of_range_count = 0

        for route in all_routes:
            coop_name = route.cooperativa.name if route.cooperativa else None

            if (
                route.cooperativa_id is not None
                and route.cooperativa is not None
                and not route.cooperativa.is_active
            ):
                omitted_inactive_coop += 1
                omitted.append(
                    OmittedRouteInfo(
                        route_id=route.id,
                        route_name=route.name,
                        omission_reason="COOPERATIVA_INACTIVA",
                        cooperativa_name=coop_name,
                    )
                )
                continue

            if not route.is_active:
                omitted_inactive += 1
                omitted.append(
                    OmittedRouteInfo(
                        route_id=route.id,
                        route_name=route.name,
                        omission_reason="INACTIVA",
                        cooperativa_name=coop_name,
                    )
                )
                continue

            if route.current_price is None:
                omitted_without_price += 1
                omitted.append(
                    OmittedRouteInfo(
                        route_id=route.id,
                        route_name=route.name,
                        omission_reason="SIN_PRECIO",
                        cooperativa_name=coop_name,
                    )
                )
                continue

            current_price = Decimal(str(route.current_price)).quantize(CENT_QUANT)
            calculated, new_price = calculate_adjusted_price(current_price, percentage)

            if new_price > PRICE_MAX:
                row_status: Literal["CAMBIA", "SIN_CAMBIO", "FUERA_DE_RANGO"] = "FUERA_DE_RANGO"
                err_msg = ERROR_PRICE_OUT_OF_RANGE
                out_of_range_count += 1
            elif new_price == current_price:
                row_status = "SIN_CAMBIO"
                err_msg = None
                unchanged_count += 1
            else:
                row_status = "CAMBIA"
                err_msg = None
                changed_count += 1

            rows.append(
                AdjustmentPreviewRow(
                    route_id=route.id,
                    route_name=route.name,
                    scope_label=coop_name if coop_name else "General",
                    cooperativa_id=route.cooperativa_id,
                    cooperativa_name=coop_name,
                    origin_name=route.origin.name if route.origin else None,
                    destination_name=route.destination.name if route.destination else None,
                    current_price=current_price,
                    calculated_price=calculated,
                    new_price=new_price,
                    status=row_status,
                    error_message=err_msg,
                )
            )

        return (
            rows,
            omitted,
            omitted_without_price,
            omitted_inactive,
            omitted_inactive_coop,
            changed_count,
            unchanged_count,
            out_of_range_count,
        )

    def preview_adjustment(
        self,
        scope: PricingScope,
        data: AdjustmentPreviewRequest,
        current_user: User,
    ) -> AdjustmentPreviewResponse:
        coop_filter = scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None
        all_routes = self.repository.list_all_scope_routes(cooperativa_id=coop_filter)
        audit_role = self._resolve_audit_role(current_user, scope)

        (
            rows,
            omitted,
            omitted_without_price,
            omitted_inactive,
            omitted_inactive_coop,
            changed_count,
            unchanged_count,
            out_of_range_count,
        ) = self._evaluate_scope_routes(all_routes, data.percentage)

        if not rows:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="PREVIEW_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    reason=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
            )

        operation_id = str(uuid.uuid4())
        version = self._compute_preview_version(data.percentage, all_routes)
        can_confirm = out_of_range_count == 0 and changed_count > 0

        return AdjustmentPreviewResponse(
            percentage=data.percentage,
            operation_id=operation_id,
            version=version,
            rows=rows,
            omitted_routes=omitted,
            omitted_without_price_count=omitted_without_price,
            omitted_inactive_count=omitted_inactive,
            omitted_inactive_cooperativa_count=omitted_inactive_coop,
            changed_count=changed_count,
            unchanged_count=unchanged_count,
            out_of_range_count=out_of_range_count,
            can_confirm=can_confirm,
        )

    def confirm_adjustment(
        self,
        scope: PricingScope,
        data: AdjustmentConfirmRequest,
        current_user: User,
    ) -> AdjustmentConfirmResponse:
        audit_role = self._resolve_audit_role(current_user, scope)

        if self.repository.operation_exists(data.operation_id):
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
            )

        coop_filter = scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None
        locked_routes = self.repository.list_all_scope_routes_for_update(cooperativa_id=coop_filter)

        current_version = self._compute_preview_version(data.percentage, locked_routes)
        if current_version != data.version:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_ADJUSTMENT_PREVIEW_STALE,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=ERROR_ADJUSTMENT_PREVIEW_STALE,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ADJUSTMENT_PREVIEW_STALE,
            )

        (
            rows,
            _omitted,
            _omitted_without_price,
            _omitted_inactive,
            _omitted_inactive_coop,
            _changed_count,
            unchanged_count,
            out_of_range_count,
        ) = self._evaluate_scope_routes(locked_routes, data.percentage)

        if not rows:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT,
            )

        if out_of_range_count > 0:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_ADJUSTMENT_OUT_OF_RANGE,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=ERROR_ADJUSTMENT_OUT_OF_RANGE,
                ),
            )
            raise HTTPException(
                status_code=VALIDATION_ERROR_STATUS,
                detail=ERROR_ADJUSTMENT_OUT_OF_RANGE,
            )

        changed_rows = [r for r in rows if r.status == "CAMBIA"]
        if not changed_rows:
            self.db.rollback()
            self.audit_service.record(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="SUCCESS",
                details="Ajuste masivo evaluado sin cambios efectivos tras redondeo",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=data.reason or "Sin cambios efectivos",
                ),
            )
            return AdjustmentConfirmResponse(
                operation_id=data.operation_id,
                percentage=data.percentage,
                applied_count=0,
                unchanged_count=unchanged_count,
                message="Ninguna ruta presentó cambios efectivos después del redondeo",
            )

        routes_by_id = {r.id: r for r in locked_routes}
        old_summary = {str(r.route_id): f"{r.current_price:.2f}" for r in changed_rows}
        new_summary = {str(r.route_id): f"{r.new_price:.2f}" for r in changed_rows}

        try:
            op_entry = PriceAdjustmentOperation(
                operation_id=data.operation_id,
                scope=scope.scope_type,
                cooperativa_id=scope.cooperativa_id,
                percentage=data.percentage,
                affected_routes=len(changed_rows),
                reason=data.reason,
                created_by_user_id=current_user.id,
            )
            self.repository.add_operation(op_entry)

            for row in changed_rows:
                route_model = routes_by_id[row.route_id]
                route_model.current_price = row.new_price
                self.repository.add_history(
                    RoutePriceHistory(
                        route_id=route_model.id,
                        previous_price=row.current_price,
                        new_price=row.new_price,
                        change_type="PORCENTAJE",
                        percentage=data.percentage,
                        reason=data.reason,
                        operation_id=data.operation_id,
                        changed_by_user_id=current_user.id,
                    )
                )

            self.db.add(
                self._build_inline_audit(
                    user_id=current_user.id,
                    action="APPLY_BULK_ADJUSTMENT",
                    entity="PRICE_ADJUSTMENT_OPERATION",
                    entity_id=op_entry.id,
                    result="SUCCESS",
                    details=(
                        f"Ajuste porcentual ({data.percentage:+.2f}%) aplicado a "
                        f"{len(changed_rows)} rutas"
                    ),
                    context=AuditContext(
                        user_role=audit_role,
                        cooperativa_id=scope.cooperativa_id,
                        operation_id=data.operation_id,
                        old_value=json.dumps(old_summary),
                        new_value=json.dumps(new_summary),
                        reason=data.reason,
                    ),
                )
            )
            self.db.commit()

            # Documented link for future Reservations module (CA-114):
            # Notify only passengers with future active reservations on any effectively changed route.
            changed_route_ids = [row.route_id for row in changed_rows]
            affected_passenger_ids = self.trip_guard.get_affected_passengers_for_routes(
                changed_route_ids
            )
            if affected_passenger_ids:
                sign = "+" if data.percentage > 0 else ""
                self.notification_service.notify_users(
                    user_ids=affected_passenger_ids,
                    title="Ajuste tarifario en rutas con reserva futura",
                    message=(
                        f"Se aplicó un ajuste tarifario ({sign}{data.percentage:.2f}%) en rutas "
                        f"donde mantiene una reserva futura pendiente."
                    ),
                )

            return AdjustmentConfirmResponse(
                operation_id=data.operation_id,
                percentage=data.percentage,
                applied_count=len(changed_rows),
                unchanged_count=unchanged_count,
                message=f"Precios actualizados exitosamente en {len(changed_rows)} ruta(s)",
            )
        except IntegrityError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
            ) from exc
        except Exception as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="APPLY_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="ERROR",
                details="Error transaccional al aplicar ajuste porcentual masivo",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.operation_id,
                    reason=data.reason,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo completar el ajuste porcentual masivo",
            ) from exc

    def get_last_reversible_adjustment(
        self,
        scope: PricingScope,
    ) -> LastReversibleOperationResponse:
        op = self.repository.get_latest_operation_for_scope(
            scope=scope.scope_type,
            cooperativa_id=scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None,
        )
        if not op or op.reverted_at is not None:
            return LastReversibleOperationResponse(has_reversible=False)

        created_by_name = (
            f"{op.created_by_user.first_name} {op.created_by_user.last_name}".strip()
            if op.created_by_user
            else None
        )
        return LastReversibleOperationResponse(
            has_reversible=True,
            operation_id=op.operation_id,
            percentage=Decimal(str(op.percentage)).quantize(CENT_QUANT),
            affected_routes=op.affected_routes,
            reason=op.reason,
            created_by_name=created_by_name,
            created_at=op.created_at,
        )

    @staticmethod
    def _compute_rollback_version(
        op: PriceAdjustmentOperation,
        routes: List[Route],
        latest_hist_by_route: dict,
    ) -> str:
        ordered = sorted(routes, key=lambda r: r.id)
        reverted_token = "1" if op.reverted_at is not None else "0"
        parts = [f"op={op.operation_id}:rev={reverted_token}"]
        for route in ordered:
            price_token = (
                f"{Decimal(str(route.current_price)).quantize(CENT_QUANT):.2f}"
                if route.current_price is not None
                else "NULL"
            )
            coop_active_token = (
                "1"
                if (
                    route.cooperativa_id is None
                    or (route.cooperativa is not None and bool(route.cooperativa.is_active))
                )
                else "0"
            )
            latest_hist = latest_hist_by_route.get(route.id)
            hist_token = str(latest_hist.id) if latest_hist else "0"
            parts.append(
                f"{route.id}:{int(bool(route.is_active))}:{coop_active_token}:{price_token}:{hist_token}"
            )
        payload = "|".join(parts)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _evaluate_rollback_rows(
        op_entries: List[RoutePriceHistory],
        routes_by_id: dict,
        latest_hist_by_route: dict,
    ):
        rows: List[RollbackPreviewRow] = []
        restorable_count = 0
        omitted_modified_count = 0
        omitted_inactive_count = 0

        for entry in op_entries:
            route: Optional[Route] = routes_by_id.get(entry.route_id)
            if route is None or entry.previous_price is None:
                continue

            coop_name = route.cooperativa.name if route.cooperativa else None
            adjusted_price = Decimal(str(entry.new_price)).quantize(CENT_QUANT)
            restored_price = Decimal(str(entry.previous_price)).quantize(CENT_QUANT)
            current_price = (
                Decimal(str(route.current_price)).quantize(CENT_QUANT)
                if route.current_price is not None
                else None
            )
            latest_hist: Optional[RoutePriceHistory] = latest_hist_by_route.get(route.id)

            was_modified_after = (
                latest_hist is None
                or latest_hist.id != entry.id
                or current_price is None
                or current_price != adjusted_price
            )
            if was_modified_after:
                row_status: Literal[
                    "RESTAURA",
                    "OMITIDA_MODIFICADA",
                    "OMITIDA_INACTIVA",
                    "OMITIDA_COOPERATIVA_INACTIVA",
                ] = "OMITIDA_MODIFICADA"
                omission_msg = "Actualizada después del ajuste masivo; se mantiene su precio vigente"
                omitted_modified_count += 1
            elif (
                route.cooperativa_id is not None
                and route.cooperativa is not None
                and not route.cooperativa.is_active
            ):
                row_status = "OMITIDA_COOPERATIVA_INACTIVA"
                omission_msg = "Cooperativa desactivada"
                omitted_inactive_count += 1
            elif not route.is_active:
                row_status = "OMITIDA_INACTIVA"
                omission_msg = "Ruta inactiva"
                omitted_inactive_count += 1
            else:
                row_status = "RESTAURA"
                omission_msg = None
                restorable_count += 1

            rows.append(
                RollbackPreviewRow(
                    route_id=route.id,
                    route_name=route.name,
                    scope_label=coop_name if coop_name else "General",
                    cooperativa_id=route.cooperativa_id,
                    cooperativa_name=coop_name,
                    origin_name=route.origin.name if route.origin else None,
                    destination_name=route.destination.name if route.destination else None,
                    current_price=current_price,
                    adjusted_price=adjusted_price,
                    restored_price=restored_price,
                    status=row_status,
                    omission_message=omission_msg,
                )
            )

        return rows, restorable_count, omitted_modified_count, omitted_inactive_count

    def preview_rollback(
        self,
        scope: PricingScope,
        current_user: User,
    ) -> RollbackPreviewResponse:
        audit_role = self._resolve_audit_role(current_user, scope)
        coop_filter = scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None
        op = self.repository.get_latest_operation_for_scope(
            scope=scope.scope_type,
            cooperativa_id=coop_filter,
        )
        if not op or op.reverted_at is not None:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="PREVIEW_BULK_ROLLBACK",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    reason=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_REVERSIBLE_ADJUSTMENT,
            )

        op_entries = self.repository.list_operation_history_entries(op.operation_id)
        route_ids = [e.route_id for e in op_entries]
        routes = self.repository.get_routes_by_ids(route_ids, for_update=False)
        routes_by_id = {r.id: r for r in routes}
        latest_hist_by_route = self.repository.get_latest_history_by_route_ids(route_ids)

        (
            rows,
            restorable_count,
            omitted_modified_count,
            omitted_inactive_count,
        ) = self._evaluate_rollback_rows(op_entries, routes_by_id, latest_hist_by_route)

        revert_operation_id = str(uuid.uuid4())
        version = self._compute_rollback_version(op, routes, latest_hist_by_route)

        return RollbackPreviewResponse(
            target_operation_id=op.operation_id,
            revert_operation_id=revert_operation_id,
            version=version,
            original_percentage=Decimal(str(op.percentage)).quantize(CENT_QUANT),
            original_created_at=op.created_at,
            original_reason=op.reason,
            rows=rows,
            restorable_count=restorable_count,
            omitted_modified_count=omitted_modified_count,
            omitted_inactive_count=omitted_inactive_count,
            can_confirm=restorable_count > 0,
        )

    def confirm_rollback(
        self,
        scope: PricingScope,
        data: RollbackConfirmRequest,
        current_user: User,
    ) -> RollbackConfirmResponse:
        audit_role = self._resolve_audit_role(current_user, scope)

        if self.repository.revert_operation_exists(data.revert_operation_id):
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
            )

        coop_filter = scope.cooperativa_id if scope.scope_type == "COOPERATIVA" else None
        op = self.repository.get_latest_operation_for_scope(
            scope=scope.scope_type,
            cooperativa_id=coop_filter,
            for_update=True,
        )
        if not op:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                result="REJECTED",
                details=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_REVERSIBLE_ADJUSTMENT,
            )

        if op.operation_id == data.target_operation_id and op.reverted_at is not None:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="REJECTED",
                details=ERROR_ROLLBACK_ALREADY_PROCESSED,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_ROLLBACK_ALREADY_PROCESSED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ROLLBACK_ALREADY_PROCESSED,
            )

        if op.operation_id != data.target_operation_id or op.reverted_at is not None:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="REJECTED",
                details=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_NO_REVERSIBLE_ADJUSTMENT,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_REVERSIBLE_ADJUSTMENT,
            )

        op_entries = self.repository.list_operation_history_entries(op.operation_id)
        route_ids = [e.route_id for e in op_entries]
        locked_routes = self.repository.get_routes_by_ids(route_ids, for_update=True)
        routes_by_id = {r.id: r for r in locked_routes}
        latest_hist_by_route = self.repository.get_latest_history_by_route_ids(route_ids)

        current_version = self._compute_rollback_version(op, locked_routes, latest_hist_by_route)
        if current_version != data.version:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="REJECTED",
                details=ERROR_ROLLBACK_PREVIEW_STALE,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_ROLLBACK_PREVIEW_STALE,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ROLLBACK_PREVIEW_STALE,
            )

        (
            rows,
            restorable_count,
            omitted_modified_count,
            omitted_inactive_count,
        ) = self._evaluate_rollback_rows(op_entries, routes_by_id, latest_hist_by_route)

        if restorable_count == 0:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="REJECTED",
                details=ERROR_NO_ELIGIBLE_ROUTES_FOR_ROLLBACK,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_NO_ELIGIBLE_ROUTES_FOR_ROLLBACK,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_NO_ELIGIBLE_ROUTES_FOR_ROLLBACK,
            )

        restored_rows = [r for r in rows if r.status == "RESTAURA"]
        omitted_total = omitted_modified_count + omitted_inactive_count
        effective_reason = data.reason or f"Reversión de ajuste masivo (+{Decimal(str(op.percentage)):.2f}%)"
        old_summary = {str(r.route_id): f"{r.current_price:.2f}" for r in restored_rows if r.current_price is not None}
        new_summary = {str(r.route_id): f"{r.restored_price:.2f}" for r in restored_rows}

        try:
            op.reverted_at = utc_now()
            op.reverted_by_user_id = current_user.id
            op.revert_reason = effective_reason
            op.revert_operation_id = data.revert_operation_id

            for row in restored_rows:
                route_model = routes_by_id[row.route_id]
                route_model.current_price = row.restored_price
                self.repository.add_history(
                    RoutePriceHistory(
                        route_id=route_model.id,
                        previous_price=row.current_price,
                        new_price=row.restored_price,
                        change_type="REVERSION",
                        percentage=None,
                        reason=effective_reason,
                        operation_id=data.revert_operation_id,
                        changed_by_user_id=current_user.id,
                    )
                )

            self.db.add(
                self._build_inline_audit(
                    user_id=current_user.id,
                    action="REVERT_BULK_ADJUSTMENT",
                    entity="PRICE_ADJUSTMENT_OPERATION",
                    entity_id=op.id,
                    result="SUCCESS",
                    details=(
                        f"Reversión de ajuste masivo (+{Decimal(str(op.percentage)):.2f}%) aplicada a "
                        f"{len(restored_rows)} ruta(s); {omitted_total} omitida(s)"
                    ),
                    context=AuditContext(
                        user_role=audit_role,
                        cooperativa_id=scope.cooperativa_id,
                        operation_id=data.revert_operation_id,
                        old_value=json.dumps(old_summary),
                        new_value=json.dumps(new_summary),
                        reason=effective_reason,
                    ),
                )
            )
            self.db.commit()

            restored_route_ids = [row.route_id for row in restored_rows]
            affected_passenger_ids = self.trip_guard.get_affected_passengers_for_routes(
                restored_route_ids
            )
            if affected_passenger_ids:
                self.notification_service.notify_users(
                    user_ids=affected_passenger_ids,
                    title="Reversión tarifaria en rutas con reserva futura",
                    message=(
                        "Se revirtió el último ajuste tarifario en rutas donde mantiene una "
                        "reserva futura pendiente."
                    ),
                )

            if omitted_total > 0:
                msg = (
                    f"Ajuste masivo revertido en {len(restored_rows)} ruta(s). "
                    f"{omitted_total} ruta(s) fueron omitidas por haber sido actualizadas o desactivadas después del ajuste."
                )
            else:
                msg = f"Ajuste masivo revertido exitosamente en {len(restored_rows)} ruta(s)"

            return RollbackConfirmResponse(
                target_operation_id=op.operation_id,
                revert_operation_id=data.revert_operation_id,
                restored_count=len(restored_rows),
                omitted_count=omitted_total,
                message=msg,
            )
        except IntegrityError as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="REJECTED",
                details=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_ADJUSTMENT_OPERATION_DUPLICATED,
            ) from exc
        except Exception as exc:
            self.audit_service.record_after_rollback(
                user_id=current_user.id,
                action="REVERT_BULK_ADJUSTMENT",
                module=AUDIT_MODULE_PRICING,
                entity="PRICE_ADJUSTMENT_OPERATION",
                entity_id=op.id,
                result="ERROR",
                details="Error transaccional al revertir ajuste porcentual masivo",
                context=AuditContext(
                    user_role=audit_role,
                    cooperativa_id=scope.cooperativa_id,
                    operation_id=data.revert_operation_id,
                    reason=effective_reason,
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo completar la reversión del ajuste porcentual masivo",
            ) from exc

    def get_route_history(
        self,
        route_id: int,
        current_user: User,
        viewer_mode: Literal["ADMIN_GENERAL", "COOP_OWN", "COOP_ADOPTED"],
    ) -> PriceHistoryResponse:
        route = self.repository.get_route_by_id(route_id)
        if not route:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La ruta especificada no existe",
            )

        if viewer_mode == "COOP_OWN":
            if route.cooperativa_id != current_user.cooperativa_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Recurso de otra cooperativa",
                )
        elif viewer_mode == "COOP_ADOPTED":
            if route.cooperativa_id is not None or not self.repository.is_general_route_adopted_by(
                current_user.cooperativa_id, route.id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="La ruta general no está adoptada por su cooperativa",
                )

        entries = self.repository.list_history_by_route(route.id)
        items = [
            PriceHistoryItemResponse(
                id=e.id,
                route_id=e.route_id,
                previous_price=(
                    Decimal(str(e.previous_price)).quantize(CENT_QUANT)
                    if e.previous_price is not None
                    else None
                ),
                new_price=Decimal(str(e.new_price)).quantize(CENT_QUANT),
                change_type=e.change_type,
                percentage=(
                    Decimal(str(e.percentage)).quantize(CENT_QUANT)
                    if e.percentage is not None
                    else None
                ),
                reason=e.reason,
                operation_id=e.operation_id,
                changed_by_user_id=e.changed_by_user_id,
                changed_by_name=(
                    f"{e.changed_by_user.first_name} {e.changed_by_user.last_name}".strip()
                    if e.changed_by_user
                    else None
                ),
                created_at=e.created_at,
            )
            for e in entries
        ]
        return PriceHistoryResponse(
            route_id=route.id,
            route_name=route.name,
            current_price=(
                Decimal(str(route.current_price)).quantize(CENT_QUANT)
                if route.current_price is not None
                else None
            ),
            items=items,
        )
