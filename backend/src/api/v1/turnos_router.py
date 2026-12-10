from datetime import date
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
from src.schemas.trip_schemas import (
    AffectedTripBatchResolveRequest,
    AffectedTripBatchResolveResponse,
    AffectedTripResolveRequest,
    EligibleBusListResponse,
    TripBatchAssignmentResponse,
    TripBatchCancelRequest,
    TripBatchCancelResponse,
    TripBusAssignManualRequest,
    TripBusBatchDirectRequest,
    TripBusReplaceRequest,
    TripCancelRequest,
    TripCreateExtra,
    TripGenerateRequest,
    TripGenerateSummaryResponse,
    TripInterruptRequest,
    TripListResponse,
    TripPairLinkRequest,
    TripResponse,
    TripSeatBlockRequest,
    TripSeatMapResponse,
    TripSeatResponse,
    TripUpdate,
)
from src.services.trip_assignment_service import TripAssignmentService
from src.services.trip_contingency_service import TripContingencyService
from src.services.trip_generation_service import TripGenerationService
from src.services.trip_guard import TripReservationGuard, get_trip_guard
from src.services.trip_lifecycle_service import TripLifecycleService
from src.services.trip_seat_service import TripSeatService
from src.services.trip_service import TripService

router = APIRouter(
    prefix="/turnos",
    tags=["Turnos"],
    route_class=AuditedTurnosRoute,
)


def get_trip_service(
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> TripService:
    return TripService(db=db, trip_guard=trip_guard)


def get_trip_generation_service(
    db: Session = Depends(get_db),
) -> TripGenerationService:
    return TripGenerationService(db=db)


def get_trip_assignment_service(
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> TripAssignmentService:
    return TripAssignmentService(db=db, trip_guard=trip_guard)


def get_trip_seat_service(
    db: Session = Depends(get_db),
) -> TripSeatService:
    return TripSeatService(db=db)


def get_trip_lifecycle_service(
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> TripLifecycleService:
    return TripLifecycleService(db=db, trip_guard=trip_guard)


def get_trip_contingency_service(
    db: Session = Depends(get_db),
    trip_guard: TripReservationGuard = Depends(get_trip_guard),
) -> TripContingencyService:
    return TripContingencyService(db=db, trip_guard=trip_guard)


@router.get(
    "",
    response_model=TripListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar turnos de la cooperativa con filtros y estado efectivo",
)
def list_trips(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    all_dates: bool = Query(default=False),
    route_id: Optional[int] = Query(default=None),
    bus_id: Optional[int] = Query(default=None),
    bus_search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    trip_type: Optional[str] = Query(default=None),
    service_category: Optional[str] = Query(default=None),
    frequency_id: Optional[int] = Query(default=None),
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: TripService = Depends(get_trip_service),
) -> TripListResponse:
    return service.list_trips(
        current_user=current_user,
        date_from=date_from,
        date_to=date_to,
        all_dates=all_dates,
        route_id=route_id,
        bus_id=bus_id,
        bus_search=bus_search,
        status_filter=status_filter,
        trip_type=trip_type,
        service_category=service_category,
        frequency_id=frequency_id,
    )


@router.post(
    "/generar",
    response_model=TripGenerateSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Generar turnos masivamente a partir de frecuencias activas",
)
def generate_trips(
    data: TripGenerateRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripGenerationService = Depends(get_trip_generation_service),
) -> TripGenerateSummaryResponse:
    return service.generate_trips(data=data, current_user=current_user)


@router.post(
    "/extra",
    response_model=TripResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un turno manual EXTRA",
)
def create_extra_trip(
    data: TripCreateExtra,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripService = Depends(get_trip_service),
) -> TripResponse:
    return service.create_extra_trip(data=data, current_user=current_user)


@router.post(
    "/asignar-lote-directo",
    response_model=TripBatchAssignmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Asignar un bus directamente a varios turnos pendientes",
)
def assign_direct_batch(
    data: TripBusBatchDirectRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripBatchAssignmentResponse:
    return service.assign_direct_batch(data=data, current_user=current_user)


@router.post(
    "/cancelar-lote",
    response_model=TripBatchCancelResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancelar en lote turnos seleccionados con resultados parciales",
)
def cancel_trips_batch(
    data: TripBatchCancelRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripLifecycleService = Depends(get_trip_lifecycle_service),
) -> TripBatchCancelResponse:
    return service.cancel_trips_batch(data=data, current_user=current_user)


@router.get(
    "/afectados",
    response_model=TripListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar turnos afectados en estado PENDIENTE_REPROGRAMACION",
)
def list_affected_trips(
    affected_cause: Optional[str] = Query(default=None),
    route_id: Optional[int] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: TripContingencyService = Depends(get_trip_contingency_service),
) -> TripListResponse:
    return service.list_affected_trips(
        current_user=current_user,
        affected_cause=affected_cause,
        route_id=route_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.post(
    "/afectados/resolver-lote",
    response_model=AffectedTripBatchResolveResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolver en lote turnos afectados (desplazar días o cancelar)",
)
def resolve_affected_trips_batch(
    data: AffectedTripBatchResolveRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripContingencyService = Depends(get_trip_contingency_service),
) -> AffectedTripBatchResolveResponse:
    return service.resolve_affected_trips_batch(data=data, current_user=current_user)


@router.post(
    "/afectados/{trip_id}/resolver",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolver individualmente un turno afectado",
)
def resolve_affected_trip(
    trip_id: int,
    data: AffectedTripResolveRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripContingencyService = Depends(get_trip_contingency_service),
) -> TripResponse:
    return service.resolve_affected_trip(
        trip_id=trip_id, data=data, current_user=current_user
    )


@router.get(
    "/{trip_id}",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar detalle de un turno",
)
def get_trip(
    trip_id: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: TripService = Depends(get_trip_service),
) -> TripResponse:
    return service.get_trip(trip_id=trip_id, current_user=current_user)


@router.put(
    "/{trip_id}",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Editar o reprogramar un turno",
)
def update_trip(
    trip_id: int,
    data: TripUpdate,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripService = Depends(get_trip_service),
) -> TripResponse:
    return service.update_trip(trip_id=trip_id, data=data, current_user=current_user)


@router.get(
    "/{trip_id}/buses-elegibles",
    response_model=EligibleBusListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar buses elegibles para asignar o reemplazar en un turno",
)
def list_eligible_buses(
    trip_id: int,
    for_replacement: bool = Query(default=False),
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> EligibleBusListResponse:
    return service.list_eligible_buses(
        trip_id=trip_id,
        current_user=current_user,
        for_replacement=for_replacement,
    )


@router.post(
    "/{trip_id}/asignar-bus",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Asignar manualmente un bus a un turno pendiente",
)
def assign_manual_bus(
    trip_id: int,
    data: TripBusAssignManualRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripResponse:
    return service.assign_manual(trip_id=trip_id, data=data, current_user=current_user)


@router.post(
    "/{trip_id}/reemplazar-bus",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Reemplazar el bus asignado a un turno",
)
def replace_trip_bus(
    trip_id: int,
    data: TripBusReplaceRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripResponse:
    return service.replace_bus(trip_id=trip_id, data=data, current_user=current_user)


@router.post(
    "/{trip_id}/desasignar-bus",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Desasignar el bus de un turno programado sin reservas",
)
def unassign_trip_bus(
    trip_id: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripResponse:
    return service.unassign_bus(trip_id=trip_id, current_user=current_user)


@router.post(
    "/{trip_id}/par",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Enlazar un turno de ida con su turno par de retorno",
)
def link_trip_pair(
    trip_id: int,
    data: TripPairLinkRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripResponse:
    return service.link_trip_pair(
        outbound_trip_id=trip_id, data=data, current_user=current_user
    )


@router.delete(
    "/{trip_id}/par",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Romper el enlace de turno par",
)
def unlink_trip_pair(
    trip_id: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripAssignmentService = Depends(get_trip_assignment_service),
) -> TripResponse:
    return service.unlink_trip_pair(trip_id=trip_id, current_user=current_user)


@router.post(
    "/{trip_id}/cancelar",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancelar un turno con motivo obligatorio",
)
def cancel_trip(
    trip_id: int,
    data: TripCancelRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripLifecycleService = Depends(get_trip_lifecycle_service),
) -> TripResponse:
    return service.cancel_trip(trip_id=trip_id, data=data, current_user=current_user)


@router.post(
    "/{trip_id}/interrumpir",
    response_model=TripResponse,
    status_code=status.HTTP_200_OK,
    summary="Registrar manualmente la interrupción de un turno en curso",
)
def interrupt_trip(
    trip_id: int,
    data: TripInterruptRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripContingencyService = Depends(get_trip_contingency_service),
) -> TripResponse:
    return service.interrupt_trip_manual(
        trip_id=trip_id, data=data, current_user=current_user
    )


@router.get(
    "/{trip_id}/asientos",
    response_model=TripSeatMapResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar el croquis e inventario de asientos del turno",
)
def get_trip_seats(
    trip_id: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_cooperativa_member),
    service: TripSeatService = Depends(get_trip_seat_service),
) -> TripSeatMapResponse:
    return service.get_seat_map(trip_id=trip_id, current_user=current_user)


@router.patch(
    "/{trip_id}/asientos/{seat_number}/bloquear",
    response_model=TripSeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Bloquear manualmente un asiento disponible del turno",
)
def block_trip_seat(
    trip_id: int,
    seat_number: int,
    data: TripSeatBlockRequest,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripSeatService = Depends(get_trip_seat_service),
) -> TripSeatResponse:
    return service.block_seat_manual(
        trip_id=trip_id,
        seat_number=seat_number,
        data=data,
        current_user=current_user,
    )


@router.patch(
    "/{trip_id}/asientos/{seat_number}/desbloquear",
    response_model=TripSeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Desbloquear manualmente un asiento del turno",
)
def unblock_trip_seat(
    trip_id: int,
    seat_number: int,
    _role_user: User = Depends(require_role("ADMIN_COOPERATIVA")),
    current_user: User = Depends(require_active_cooperativa),
    service: TripSeatService = Depends(get_trip_seat_service),
) -> TripSeatResponse:
    return service.unblock_seat_manual(
        trip_id=trip_id,
        seat_number=seat_number,
        current_user=current_user,
    )
