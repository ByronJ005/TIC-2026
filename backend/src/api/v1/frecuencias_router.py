from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.api.v1.turnos_audit_route import AuditedTurnosRoute
from src.core.dependencies import get_db
from src.core.permissions import (
    require_active_cooperativa,
    require_cooperativa_member,
    require_role,
)
from src.models.user import User
from src.schemas.frequency_schemas import (
    FrequencyCreate,
    FrequencyListResponse,
    FrequencyResponse,
    FrequencyStatusUpdate,
    FrequencyUpdate,
)
from src.services.frequency_service import FrequencyService

router = APIRouter(
    prefix="/frecuencias",
    tags=["Frecuencias de Turnos"],
    route_class=AuditedTurnosRoute,
)


def get_frequency_service(db: Session = Depends(get_db)) -> FrequencyService:
    return FrequencyService(db=db)


@router.get(
    "",
    response_model=FrequencyListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar frecuencias de la cooperativa del usuario autenticado",
)
def list_frequencies(
    route_id: Optional[int] = Query(default=None),
    mode: Optional[str] = Query(default=None),
    service_category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: FrequencyService = Depends(get_frequency_service),
) -> FrequencyListResponse:
    return service.list_frequencies(
        current_user=current_user,
        route_id=route_id,
        mode=mode,
        service_category=service_category,
        status_filter=status_filter,
    )


@router.get(
    "/{frequency_id}",
    response_model=FrequencyResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar una frecuencia de la cooperativa",
)
def get_frequency(
    frequency_id: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: FrequencyService = Depends(get_frequency_service),
) -> FrequencyResponse:
    return service.get_frequency(frequency_id=frequency_id, current_user=current_user)


@router.post(
    "",
    response_model=FrequencyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una nueva frecuencia de salida",
)
def create_frequency(
    data: FrequencyCreate,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: FrequencyService = Depends(get_frequency_service),
) -> FrequencyResponse:
    return service.create_frequency(data=data, current_user=current_user)


@router.put(
    "/{frequency_id}",
    response_model=FrequencyResponse,
    status_code=status.HTTP_200_OK,
    summary="Editar una frecuencia de salida",
)
def update_frequency(
    frequency_id: int,
    data: FrequencyUpdate,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: FrequencyService = Depends(get_frequency_service),
) -> FrequencyResponse:
    return service.update_frequency(
        frequency_id=frequency_id, data=data, current_user=current_user
    )


@router.patch(
    "/{frequency_id}/estado",
    response_model=FrequencyResponse,
    status_code=status.HTTP_200_OK,
    summary="Activar o desactivar una frecuencia",
)
def change_frequency_status(
    frequency_id: int,
    data: FrequencyStatusUpdate,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: FrequencyService = Depends(get_frequency_service),
) -> FrequencyResponse:
    return service.change_frequency_status(
        frequency_id=frequency_id, data=data, current_user=current_user
    )
