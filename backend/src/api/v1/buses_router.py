from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.api.v1.buses_audit_route import AuditedBusRoute
from src.core.dependencies import get_db
from src.core.permissions import (
    require_active_cooperativa,
    require_cooperativa_member,
    require_role,
)
from src.models.user import User
from src.schemas.bus_schemas import (
    BusBatchCreate,
    BusBatchCreatedResponse,
    BusCreate,
    BusDeactivationImpactResponse,
    BusListResponse,
    BusResponse,
    BusSeatMapResponse,
    BusSeatResponse,
    BusSeatStatusUpdate,
    BusStatusUpdate,
    BusUpdate,
)
from src.schemas.trip_schemas import (
    BusEmergencyDeactivationRequest,
    BusEmergencyDeactivationResponse,
)
from src.services.bus_service import BusService
from src.services.trip_contingency_service import TripContingencyService
from src.services.trip_guard import TripReservationGuard, get_trip_guard

router = APIRouter(
    prefix="/buses",
    tags=["Buses y Asientos"],
    route_class=AuditedBusRoute,
)


def get_bus_service(
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> BusService:
    return BusService(db=db, trip_guard=trip_guard)


@router.get(
    "",
    response_model=BusListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar buses de la cooperativa del usuario autenticado",
)
def list_buses(
    search: Optional[str] = Query(default=None, description="Buscar por número de bus o placa"),
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filtrar por estado (EN_SERVICIO, EN_REPOSO, INACTIVO)",
    ),
    bus_type: Optional[str] = Query(
        default=None,
        description="Filtrar por tipo de bus (ESTANDAR, DOBLE_PISO)",
    ),
    offset: int = Query(default=0, ge=0),
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: BusService = Depends(get_bus_service),
) -> BusListResponse:
    return service.list_buses(
        cooperativa_id=current_user.cooperativa_id,
        search=search,
        status_filter=status_filter,
        bus_type=bus_type,
        offset=offset,
        limit=limit,
    )


@router.post(
    "",
    response_model=BusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo bus individual y generar sus asientos",
)
def create_bus(
    data: BusCreate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: BusService = Depends(get_bus_service),
) -> BusResponse:
    return service.create_bus(
        cooperativa_id=current_user.cooperativa_id,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/lote",
    response_model=BusBatchCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un lote de hasta 30 buses de forma atómica",
)
def create_buses_batch(
    data: BusBatchCreate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: BusService = Depends(get_bus_service),
) -> BusBatchCreatedResponse:
    return service.create_buses_batch(
        cooperativa_id=current_user.cooperativa_id,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/{bus_id}",
    response_model=BusResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el detalle de un bus propio",
)
def get_bus(
    bus_id: int,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: BusService = Depends(get_bus_service),
) -> BusResponse:
    return service.get_bus(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        current_user=current_user,
    )


@router.put(
    "/{bus_id}",
    response_model=BusResponse,
    status_code=status.HTTP_200_OK,
    summary="Editar datos y estructura permitida de un bus propio",
)
def update_bus(
    bus_id: int,
    data: BusUpdate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: BusService = Depends(get_bus_service),
) -> BusResponse:
    return service.update_bus(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/{bus_id}/impacto-desactivacion",
    response_model=BusDeactivationImpactResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el impacto en turnos y reservas antes de desactivar un bus",
)
def get_bus_deactivation_impact(
    bus_id: int,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: BusService = Depends(get_bus_service),
) -> BusDeactivationImpactResponse:
    return service.get_deactivation_impact(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        current_user=current_user,
    )


@router.patch(
    "/{bus_id}/estado",
    response_model=BusResponse,
    status_code=status.HTTP_200_OK,
    summary="Cambiar el estado operativo, desactivar o reactivar un bus propio",
)
def change_bus_status(
    bus_id: int,
    data: BusStatusUpdate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: BusService = Depends(get_bus_service),
) -> BusResponse:
    return service.change_status(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        data=data,
        current_user=current_user,
    )


@router.post(
    "/{bus_id}/baja-emergencia",
    response_model=BusEmergencyDeactivationResponse,
    status_code=status.HTTP_200_OK,
    summary="Ejecutar baja de emergencia de un bus con turno en curso",
)
def emergency_deactivate_bus(
    bus_id: int,
    data: BusEmergencyDeactivationRequest,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> BusEmergencyDeactivationResponse:
    return TripContingencyService(
        db=db, trip_guard=trip_guard
    ).execute_emergency_bus_deactivation(
        bus_id=bus_id,
        data=data,
        current_user=current_user,
    )


@router.get(
    "/{bus_id}/asientos",
    response_model=BusSeatMapResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el croquis y estado de los asientos de un bus propio",
)
def list_bus_seats(
    bus_id: int,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    member_user: User = Depends(require_cooperativa_member),
    service: BusService = Depends(get_bus_service),
) -> BusSeatMapResponse:
    return service.list_seats(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        current_user=current_user,
    )


@router.patch(
    "/{bus_id}/asientos/{seat_number}",
    response_model=BusSeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Activar o desactivar un asiento individual de un bus propio",
)
def update_bus_seat_status(
    bus_id: int,
    seat_number: int,
    data: BusSeatStatusUpdate,
    current_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    active_user: User = Depends(require_active_cooperativa),
    service: BusService = Depends(get_bus_service),
) -> BusSeatResponse:
    return service.update_seat_status(
        cooperativa_id=current_user.cooperativa_id,
        bus_id=bus_id,
        seat_number=seat_number,
        data=data,
        current_user=current_user,
    )
