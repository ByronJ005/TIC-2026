from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.core.dependencies import get_db
from src.schemas.public_catalog_schemas import (
    PublicCooperativeListResponse,
    PublicFrequencyListResponse,
    PublicLocalityListResponse,
    PublicTripDetailResponse,
    PublicTripListResponse,
    PublicTripSeatMapResponse,
)
from src.services.public_catalog_service import PublicCatalogService
from src.services.public_trip_search_service import PublicTripSearchService

router = APIRouter(prefix="/catalogo", tags=["Catálogo Público de Turnos"])


def get_public_catalog_service(db: Session = Depends(get_db)) -> PublicCatalogService:
    return PublicCatalogService(db)


def get_public_trip_search_service(
    db: Session = Depends(get_db),
) -> PublicTripSearchService:
    return PublicTripSearchService(db)


@router.get(
    "/cooperativas",
    response_model=PublicCooperativeListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar cooperativas activas (consulta pública)",
)
def list_public_cooperatives(
    service: PublicCatalogService = Depends(get_public_catalog_service),
) -> PublicCooperativeListResponse:
    return service.list_cooperatives()


@router.get(
    "/cooperativas/{cooperativa_id}/frecuencias",
    response_model=PublicFrequencyListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar frecuencias activas de una cooperativa (consulta pública)",
)
def list_public_cooperative_frequencies(
    cooperativa_id: int,
    service: PublicCatalogService = Depends(get_public_catalog_service),
) -> PublicFrequencyListResponse:
    return service.list_cooperative_frequencies(cooperativa_id)


@router.get(
    "/localidades",
    response_model=PublicLocalityListResponse,
    status_code=status.HTTP_200_OK,
    summary="Listar catálogo completo de localidades activas (consulta pública)",
)
def list_public_localities(
    search: str = Query("", description="Filtro opcional por nombre de localidad"),
    service: PublicCatalogService = Depends(get_public_catalog_service),
) -> PublicLocalityListResponse:
    return service.list_localities(search=search)


@router.get(
    "/turnos",
    response_model=PublicTripListResponse,
    status_code=status.HTTP_200_OK,
    summary="Buscar turnos elegibles por origen, destino y fecha (consulta pública)",
)
def search_public_trips(
    origin_id: int = Query(..., ge=1, description="ID de la localidad de origen"),
    destination_id: int = Query(..., ge=1, description="ID de la localidad de destino"),
    travel_date: date = Query(..., alias="date", description="Fecha local de viaje (YYYY-MM-DD)"),
    service: PublicTripSearchService = Depends(get_public_trip_search_service),
) -> PublicTripListResponse:
    return service.search_trips(
        origin_id=origin_id,
        destination_id=destination_id,
        travel_date=travel_date,
    )


@router.get(
    "/turnos/{trip_id}",
    response_model=PublicTripDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar detalle público de un turno con paradas intermedias",
)
def get_public_trip_detail(
    trip_id: int,
    service: PublicTripSearchService = Depends(get_public_trip_search_service),
) -> PublicTripDetailResponse:
    return service.get_trip_detail(trip_id)


@router.get(
    "/turnos/{trip_id}/asientos",
    response_model=PublicTripSeatMapResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar croquis público de asientos de un turno",
)
def get_public_trip_seat_map(
    trip_id: int,
    service: PublicTripSearchService = Depends(get_public_trip_search_service),
) -> PublicTripSeatMapResponse:
    return service.get_trip_seat_map(trip_id)
