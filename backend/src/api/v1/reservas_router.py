from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.dependencies import get_db
from src.core.permissions import require_role
from src.core.rate_limiter import reservation_rate_limiter
from src.core.reservations import ERROR_RATE_LIMIT_EXCEEDED
from src.models.user import User, UserRole
from src.schemas.reservation_schemas import (
    ReservationCreate,
    ReservationListResponse,
    ReservationResponse,
)
from src.services.reservation_service import ReservationService

router = APIRouter(prefix="/reservas", tags=["Reservas de Pasajeros"])


def get_reservation_service(db: Session = Depends(get_db)) -> ReservationService:
    return ReservationService(db)


def enforce_reservation_rate_limit(
    current_user: User = Depends(require_role(UserRole.PASAJERO)),
) -> User:
    allowed, retry_after = reservation_rate_limiter.check_and_record(
        f"user:{current_user.id}",
        max_attempts=settings.RESERVATION_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.RESERVATION_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=ERROR_RATE_LIMIT_EXCEEDED,
            headers={"Retry-After": str(retry_after)},
        )
    return current_user


@router.post(
    "",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una reserva de pasajero",
)
def create_reservation(
    data: ReservationCreate,
    current_user: User = Depends(enforce_reservation_rate_limit),
    service: ReservationService = Depends(get_reservation_service),
) -> ReservationResponse:
    return service.create_reservation(current_user=current_user, data=data)


@router.get(
    "/mias",
    response_model=ReservationListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar las reservas del pasajero autenticado",
)
def list_my_reservations(
    current_user: User = Depends(require_role(UserRole.PASAJERO)),
    service: ReservationService = Depends(get_reservation_service),
) -> ReservationListResponse:
    return service.list_my_reservations(current_user=current_user)


@router.get(
    "/{reservation_id}",
    response_model=ReservationResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar detalle de una reserva propia",
)
def get_my_reservation(
    reservation_id: int,
    current_user: User = Depends(require_role(UserRole.PASAJERO)),
    service: ReservationService = Depends(get_reservation_service),
) -> ReservationResponse:
    return service.get_my_reservation(
        current_user=current_user,
        reservation_id=reservation_id,
    )
