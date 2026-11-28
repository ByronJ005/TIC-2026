from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.core.dependencies import get_db
from src.core.permissions import require_role
from src.models.user import User
from src.schemas.pricing_schemas import TerminalParametersResponse
from src.services.terminal_parameters_service import TerminalParametersService

router = APIRouter(
    prefix="/parametros-tarifarios",
    tags=["Parámetros Tarifarios Nacionales y del Terminal"],
)


def get_parameters_service(db: Session = Depends(get_db)) -> TerminalParametersService:
    return TerminalParametersService(db)


@router.get(
    "",
    response_model=TerminalParametersResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar en modo solo lectura las tarifas preferenciales nacionales y la tasa del terminal",
)
def get_terminal_fare_parameters(
    current_user: User = Depends(require_role("ADMIN_GENERAL", "ADMIN_COOPERATIVA")),
    service: TerminalParametersService = Depends(get_parameters_service),
) -> TerminalParametersResponse:
    return service.get_parameters()
