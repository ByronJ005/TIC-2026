from datetime import datetime, time
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.datetime_utils import utc_now
from src.core.trips import is_route_effectively_suspended, mask_to_weekdays
from src.models.route import Route
from src.repositories.public_catalog_repository import PublicCatalogRepository
from src.schemas.public_catalog_schemas import (
    PublicCooperativeItem,
    PublicCooperativeListResponse,
    PublicFrequencyItem,
    PublicFrequencyListResponse,
    PublicLocalityItem,
    PublicLocalityListResponse,
)

ERROR_COOPERATIVE_NOT_FOUND = "Cooperativa no encontrada"


def _format_hhmm(value: Optional[time]) -> Optional[str]:
    if value is None:
        return None
    return value.strftime("%H:%M")


def _is_route_usable_by_cooperative(
    route: Optional[Route],
    cooperativa_id: int,
    now: datetime,
) -> bool:
    if route is None or not route.is_active:
        return False
    if is_route_effectively_suspended(route, now):
        return False
    if route.cooperativa_id is None:
        return any(
            adoption.cooperativa_id == cooperativa_id and adoption.is_active
            for adoption in (route.adoptions or [])
        )
    return route.cooperativa_id == cooperativa_id


class PublicCatalogService:
    """Public read-only catalog service for cooperatives, frequencies, and localities."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = PublicCatalogRepository(db)

    def list_cooperatives(self) -> PublicCooperativeListResponse:
        coops = self.repo.list_active_cooperatives()
        items = [PublicCooperativeItem.model_validate(c) for c in coops]
        return PublicCooperativeListResponse(items=items, total=len(items))

    def list_cooperative_frequencies(
        self,
        cooperativa_id: int,
        *,
        now: Optional[datetime] = None,
    ) -> PublicFrequencyListResponse:
        coop = self.repo.get_active_cooperative_by_id(cooperativa_id)
        if coop is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_COOPERATIVE_NOT_FOUND,
            )

        ref_now = now or utc_now()
        frequencies = self.repo.list_active_frequencies_by_cooperative(cooperativa_id)
        items = []
        for freq in frequencies:
            route = freq.route
            if not _is_route_usable_by_cooperative(route, cooperativa_id, ref_now):
                continue
            items.append(
                PublicFrequencyItem(
                    id=freq.id,
                    cooperativa_id=freq.cooperativa_id,
                    route_id=freq.route_id,
                    route_name=route.name,
                    origin_id=route.origin_id,
                    origin_name=route.origin.name if route.origin else "",
                    destination_id=route.destination_id,
                    destination_name=route.destination.name if route.destination else "",
                    mode=freq.mode,
                    departure_time=_format_hhmm(freq.departure_time),
                    start_time=_format_hhmm(freq.start_time),
                    end_time=_format_hhmm(freq.end_time),
                    interval_minutes=freq.interval_minutes,
                    weekdays=mask_to_weekdays(freq.weekdays_mask),
                    valid_from=freq.valid_from,
                    valid_until=freq.valid_until,
                    service_category=freq.service_category,
                )
            )

        return PublicFrequencyListResponse(
            cooperativa=PublicCooperativeItem.model_validate(coop),
            items=items,
            total=len(items),
        )

    def list_localities(self, search: str = "") -> PublicLocalityListResponse:
        localities = self.repo.list_active_localities(search=search)
        items = [PublicLocalityItem.model_validate(loc) for loc in localities]
        return PublicLocalityListResponse(items=items, total=len(items))
