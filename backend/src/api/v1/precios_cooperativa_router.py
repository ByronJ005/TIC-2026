from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.api.v1.pricing_audit_route import AuditedPricingRoute
from src.core.dependencies import get_db
from src.core.permissions import (
    require_active_cooperativa,
    require_cooperativa_member,
    require_role,
)
from src.models.user import User
from src.schemas.pricing_schemas import (
    AdjustmentConfirmRequest,
    AdjustmentConfirmResponse,
    AdjustmentPreviewRequest,
    AdjustmentPreviewResponse,
    CooperativaPricingContextResponse,
    LastReversibleOperationResponse,
    PriceFixedRequest,
    PriceHistoryResponse,
    RollbackConfirmRequest,
    RollbackConfirmResponse,
    RollbackPreviewResponse,
    RoutePriceItemResponse,
)
from src.services.route_pricing_service import PricingScope, RoutePricingService

router = APIRouter(
    prefix="/precios-cooperativa",
    tags=["Precios de Cooperativa"],
    route_class=AuditedPricingRoute,
)


def get_pricing_service(db: Session = Depends(get_db)) -> RoutePricingService:
    return RoutePricingService(db)


@router.get(
    "/contexto",
    response_model=CooperativaPricingContextResponse,
    status_code=status.HTTP_200_OK,
    summary="Obtener estado de la cooperativa del usuario autenticado",
)
def get_cooperativa_pricing_context(
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> CooperativaPricingContextResponse:
    return service.get_cooperativa_context(current_user.cooperativa_id)


@router.get(
    "/generales",
    response_model=List[RoutePriceItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Listar en solo lectura los precios vigentes de las rutas generales adoptadas",
)
def list_adopted_general_route_prices(
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> List[RoutePriceItemResponse]:
    return service.list_adopted_general_routes(current_user.cooperativa_id)


@router.get(
    "/generales/{route_id}/historial",
    response_model=PriceHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar en solo lectura el historial de precios de una ruta general adoptada",
)
def get_adopted_general_route_history(
    route_id: int,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> PriceHistoryResponse:
    return service.get_route_history(
        route_id=route_id,
        current_user=current_user,
        viewer_mode="COOP_ADOPTED",
    )


@router.get(
    "/rutas",
    response_model=List[RoutePriceItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Listar rutas específicas propias de la cooperativa con su precio vigente",
)
def list_cooperativa_specific_route_prices(
    origin_id: Optional[int] = Query(None),
    destination_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    has_price: Optional[bool] = Query(None),
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> List[RoutePriceItemResponse]:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.list_routes_for_scope(
        scope=scope,
        origin_id=origin_id,
        destination_id=destination_id,
        is_active=is_active,
        has_price=has_price,
    )


@router.get(
    "/rutas/{route_id}/historial",
    response_model=PriceHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el historial cronológico de precios de una ruta específica propia",
)
def get_cooperativa_specific_route_history(
    route_id: int,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> PriceHistoryResponse:
    return service.get_route_history(
        route_id=route_id,
        current_user=current_user,
        viewer_mode="COOP_OWN",
    )


@router.put(
    "/rutas/{route_id}/precio",
    response_model=RoutePriceItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Asignar o editar el precio fijo individual de una ruta específica propia",
)
def set_cooperativa_specific_route_fixed_price(
    route_id: int,
    data: PriceFixedRequest,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RoutePriceItemResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.set_fixed_price(
        scope=scope,
        route_id=route_id,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/ajuste/vista-previa",
    response_model=AdjustmentPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Previsualizar ajuste porcentual masivo sobre rutas específicas propias activas con precio",
)
def preview_cooperativa_routes_adjustment(
    data: AdjustmentPreviewRequest,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: RoutePricingService = Depends(get_pricing_service),
) -> AdjustmentPreviewResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.preview_adjustment(
        scope=scope,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/ajuste/confirmar",
    response_model=AdjustmentConfirmResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirmar y persistir ajuste porcentual masivo sobre rutas específicas propias",
)
def confirm_cooperativa_routes_adjustment(
    data: AdjustmentConfirmRequest,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: RoutePricingService = Depends(get_pricing_service),
) -> AdjustmentConfirmResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.confirm_adjustment(
        scope=scope,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/ajuste/ultimo-reversible",
    response_model=LastReversibleOperationResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar si existe un último ajuste masivo de la cooperativa pendiente de reversión",
)
def get_cooperativa_last_reversible_adjustment(
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: RoutePricingService = Depends(get_pricing_service),
) -> LastReversibleOperationResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.get_last_reversible_adjustment(scope=scope)


@router.post(
    "/ajuste/reversion/vista-previa",
    response_model=RollbackPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Generar vista previa de reversión del último ajuste masivo propio",
)
def preview_cooperativa_routes_rollback(
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RollbackPreviewResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.preview_rollback(
        scope=scope,
        current_user=current_user,
    )


@router.post(
    "/ajuste/reversion/confirmar",
    response_model=RollbackConfirmResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirmar reversión del último ajuste masivo propio",
)
def confirm_cooperativa_routes_rollback(
    data: RollbackConfirmRequest,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RollbackConfirmResponse:
    scope = PricingScope(scope_type="COOPERATIVA", cooperativa_id=current_user.cooperativa_id)
    return service.confirm_rollback(
        scope=scope,
        data=data,
        current_user=current_user,
    )
