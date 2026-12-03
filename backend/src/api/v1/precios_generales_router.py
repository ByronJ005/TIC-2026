from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.api.v1.pricing_audit_route import AuditedPricingRoute
from src.core.dependencies import get_db
from src.core.permissions import require_role
from src.models.user import User
from src.schemas.pricing_schemas import (
    AdjustmentConfirmRequest,
    AdjustmentConfirmResponse,
    AdjustmentPreviewRequest,
    AdjustmentPreviewResponse,
    CooperativaSpecificPricesGroupResponse,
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
    prefix="/precios-generales",
    tags=["Precios Generales"],
    route_class=AuditedPricingRoute,
)

GENERAL_SCOPE = PricingScope(scope_type="GENERAL", cooperativa_id=None)


def get_pricing_service(db: Session = Depends(get_db)) -> RoutePricingService:
    return RoutePricingService(db)


@router.get(
    "/rutas",
    response_model=List[RoutePriceItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Listar rutas generales con su precio vigente",
)
def list_general_route_prices(
    origin_id: Optional[int] = Query(None),
    destination_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    has_price: Optional[bool] = Query(None),
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> List[RoutePriceItemResponse]:
    return service.list_routes_for_scope(
        scope=GENERAL_SCOPE,
        origin_id=origin_id,
        destination_id=destination_id,
        is_active=is_active,
        has_price=has_price,
    )


@router.put(
    "/rutas/{route_id}/precio",
    response_model=RoutePriceItemResponse,
    status_code=status.HTTP_200_OK,
    summary="Asignar o editar el precio fijo individual de una ruta general",
)
def set_general_route_fixed_price(
    route_id: int,
    data: PriceFixedRequest,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RoutePriceItemResponse:
    return service.set_fixed_price(
        scope=GENERAL_SCOPE,
        route_id=route_id,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/ajuste/vista-previa",
    response_model=AdjustmentPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Previsualizar ajuste porcentual masivo sobre rutas generales activas con precio",
)
def preview_general_routes_adjustment(
    data: AdjustmentPreviewRequest,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> AdjustmentPreviewResponse:
    return service.preview_adjustment(
        scope=GENERAL_SCOPE,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/ajuste/confirmar",
    response_model=AdjustmentConfirmResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirmar y persistir ajuste porcentual masivo sobre rutas generales",
)
def confirm_general_routes_adjustment(
    data: AdjustmentConfirmRequest,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> AdjustmentConfirmResponse:
    return service.confirm_adjustment(
        scope=GENERAL_SCOPE,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/ajuste/ultimo-reversible",
    response_model=LastReversibleOperationResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar si existe un último ajuste masivo del terminal pendiente de reversión",
)
def get_general_last_reversible_adjustment(
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> LastReversibleOperationResponse:
    return service.get_last_reversible_adjustment(scope=GENERAL_SCOPE)


@router.post(
    "/ajuste/reversion/vista-previa",
    response_model=RollbackPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Generar vista previa de reversión del último ajuste masivo del terminal",
)
def preview_general_routes_rollback(
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RollbackPreviewResponse:
    return service.preview_rollback(
        scope=GENERAL_SCOPE,
        current_user=current_user,
    )


@router.post(
    "/ajuste/reversion/confirmar",
    response_model=RollbackConfirmResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirmar reversión del último ajuste masivo del terminal",
)
def confirm_general_routes_rollback(
    data: RollbackConfirmRequest,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> RollbackConfirmResponse:
    return service.confirm_rollback(
        scope=GENERAL_SCOPE,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/rutas/{route_id}/historial",
    response_model=PriceHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el historial cronológico de precios de una ruta general",
)
def get_general_route_price_history(
    route_id: int,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> PriceHistoryResponse:
    return service.get_route_history(
        route_id=route_id,
        current_user=current_user,
        viewer_mode="ADMIN_GENERAL",
    )


@router.get(
    "/especificas",
    response_model=List[CooperativaSpecificPricesGroupResponse],
    status_code=status.HTTP_200_OK,
    summary="Supervisar en solo lectura los precios de rutas específicas agrupados por cooperativa",
)
def list_specific_routes_prices_supervision(
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> List[CooperativaSpecificPricesGroupResponse]:
    return service.list_specific_routes_supervision()


@router.get(
    "/especificas/{route_id}/historial",
    response_model=PriceHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar en solo lectura el historial de precios de una ruta específica de cooperativa",
)
def get_specific_route_price_history_supervision(
    route_id: int,
    current_user: User = Depends(require_role("ADMIN_GENERAL")),
    service: RoutePricingService = Depends(get_pricing_service),
) -> PriceHistoryResponse:
    return service.get_route_history(
        route_id=route_id,
        current_user=current_user,
        viewer_mode="ADMIN_GENERAL",
    )
