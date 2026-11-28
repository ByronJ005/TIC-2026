from typing import List
from fastapi import APIRouter, Depends, status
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
    CooperativaFareCreate,
    CooperativaFareResponse,
    CooperativaFareStatusUpdate,
    CooperativaFareUpdate,
)
from src.services.cooperativa_fare_service import CooperativaFareService

router = APIRouter(
    prefix="/tarifas-cooperativa",
    tags=["Tarifas de Cooperativa"],
    route_class=AuditedPricingRoute,
)


def get_fare_service(db: Session = Depends(get_db)) -> CooperativaFareService:
    return CooperativaFareService(db)


@router.get(
    "",
    response_model=List[CooperativaFareResponse],
    status_code=status.HTTP_200_OK,
    summary="Listar tarifas propias de la cooperativa del usuario autenticado",
)
def list_cooperativa_fares(
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: CooperativaFareService = Depends(get_fare_service),
) -> List[CooperativaFareResponse]:
    return service.list_fares(current_user.cooperativa_id)


@router.post(
    "",
    response_model=CooperativaFareResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una nueva tarifa propia de la cooperativa",
)
def create_cooperativa_fare(
    data: CooperativaFareCreate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: CooperativaFareService = Depends(get_fare_service),
) -> CooperativaFareResponse:
    return service.create_fare(
        cooperativa_id=current_user.cooperativa_id,
        data=data,
        current_user=current_user,
    )


@router.put(
    "/{fare_id}",
    response_model=CooperativaFareResponse,
    status_code=status.HTTP_200_OK,
    summary="Editar una tarifa propia de la cooperativa",
)
def update_cooperativa_fare(
    fare_id: int,
    data: CooperativaFareUpdate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: CooperativaFareService = Depends(get_fare_service),
) -> CooperativaFareResponse:
    return service.update_fare(
        cooperativa_id=current_user.cooperativa_id,
        fare_id=fare_id,
        data=data,
        current_user=current_user,
    )


@router.patch(
    "/{fare_id}/estado",
    response_model=CooperativaFareResponse,
    status_code=status.HTTP_200_OK,
    summary="Activar o desactivar (baja lógica) una tarifa propia de la cooperativa",
)
def update_cooperativa_fare_status(
    fare_id: int,
    data: CooperativaFareStatusUpdate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: CooperativaFareService = Depends(get_fare_service),
) -> CooperativaFareResponse:
    return service.update_fare_status(
        cooperativa_id=current_user.cooperativa_id,
        fare_id=fare_id,
        data=data,
        current_user=current_user,
    )
