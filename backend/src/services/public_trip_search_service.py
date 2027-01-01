from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.datetime_utils import as_utc, ecuador_local_date, ecuador_today, utc_now
from src.core.pricing import compute_effective_trip_price
from src.core.trips import (
    TripSeatStatus,
    TripStatus,
    compute_effective_status,
    compute_sales_windows,
)
from src.models.trip import Trip
from src.repositories.public_catalog_repository import PublicCatalogRepository
from src.schemas.public_catalog_schemas import (
    PublicRouteStopItem,
    PublicTripDetailResponse,
    PublicTripItem,
    PublicTripListResponse,
    PublicTripSeatItem,
    PublicTripSeatMapResponse,
)
from src.services.public_catalog_service import _is_route_usable_by_cooperative

ERROR_SAME_ORIGIN_DESTINATION = "El origen y el destino deben ser distintos"
ERROR_PAST_TRAVEL_DATE = "La fecha de viaje no puede ser anterior a la fecha actual"
ERROR_TRIP_NOT_FOUND = "Turno no encontrado o no disponible para consulta pública"


class PublicTripSearchService:
    """Public read-only service for passenger trip search, trip details, and seat map."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = PublicCatalogRepository(db)

    def _is_trip_publicly_eligible(self, trip: Trip, ref_now: datetime) -> bool:
        if trip.bus_id is None or trip.bus is None:
            return False
        if trip.cooperativa is None or not trip.cooperativa.is_active:
            return False
        if not _is_route_usable_by_cooperative(trip.route, trip.cooperativa_id, ref_now):
            return False

        eff_status = compute_effective_status(trip, ref_now)
        if eff_status != TripStatus.PROGRAMADO.value:
            return False

        seats = list(trip.seats or [])
        available_seats = sum(
            1 for s in seats if s.status == TripSeatStatus.DISPONIBLE.value
        )
        windows = compute_sales_windows(
            effective_status=eff_status,
            has_bus=True,
            departure_at=trip.departure_at,
            available_seats=available_seats,
            now=ref_now,
        )
        # Keep sold-out trips visible as "Agotado" while the online sales window is open.
        return as_utc(ref_now) <= windows.online_sales_closes_at

    def _to_public_trip_item(self, trip: Trip) -> PublicTripItem:
        route = trip.route
        bus = trip.bus
        coop = trip.cooperativa
        fare = trip.surcharge_fare

        seats = list(trip.seats or [])
        total_seats = len(seats)
        available_seats = sum(
            1 for s in seats if s.status == TripSeatStatus.DISPONIBLE.value
        )

        base_price = route.current_price if route else None
        surcharge_pct = fare.percentage if fare else None
        effective_price = compute_effective_trip_price(base_price, surcharge_pct)

        return PublicTripItem(
            id=trip.id,
            cooperativa_id=trip.cooperativa_id,
            cooperativa_name=coop.name,
            cooperativa_logo_url=coop.logo_url,
            route_id=trip.route_id,
            route_name=route.name,
            origin_id=route.origin_id,
            origin_name=route.origin.name if route.origin else "",
            destination_id=route.destination_id,
            destination_name=route.destination.name if route.destination else "",
            distance_km=route.distance_km,
            estimated_time_minutes=route.estimated_time_minutes,
            departure_at=as_utc(trip.departure_at),  # type: ignore[arg-type]
            estimated_arrival_at=as_utc(trip.estimated_arrival_at),  # type: ignore[arg-type]
            local_date=ecuador_local_date(trip.departure_at),
            bus_number=bus.bus_number,
            bus_type=bus.bus_type,
            bus_brand=bus.brand,
            service_category=trip.service_category,
            base_price=base_price,
            surcharge_percentage=surcharge_pct,
            effective_price=effective_price,
            total_seats=total_seats,
            available_seats=available_seats,
            is_sold_out=(available_seats == 0),
        )

    def search_trips(
        self,
        *,
        origin_id: int,
        destination_id: int,
        travel_date: date,
        now: Optional[datetime] = None,
    ) -> PublicTripListResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        if origin_id == destination_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=ERROR_SAME_ORIGIN_DESTINATION,
            )
        if travel_date < ecuador_today(ref_now):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=ERROR_PAST_TRAVEL_DATE,
            )

        candidates = self.repo.search_candidate_trips(
            origin_id=origin_id,
            destination_id=destination_id,
            travel_date=travel_date,
        )
        eligible = [
            trip for trip in candidates if self._is_trip_publicly_eligible(trip, ref_now)
        ]
        eligible.sort(key=lambda t: (as_utc(t.departure_at), t.id))

        items = [self._to_public_trip_item(trip) for trip in eligible]
        return PublicTripListResponse(items=items, total=len(items))

    def get_trip_detail(
        self,
        trip_id: int,
        *,
        now: Optional[datetime] = None,
    ) -> PublicTripDetailResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        trip = self.repo.get_trip_with_details(trip_id)
        if trip is None or not self._is_trip_publicly_eligible(trip, ref_now):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_TRIP_NOT_FOUND,
            )

        base_item = self._to_public_trip_item(trip)
        ordered_stops = sorted(trip.route.stops or [], key=lambda s: s.stop_order)
        stops = [
            PublicRouteStopItem(
                id=stop.id,
                locality_id=stop.locality_id,
                locality_name=stop.locality.name if stop.locality else "",
                stop_order=stop.stop_order,
            )
            for stop in ordered_stops
        ]
        return PublicTripDetailResponse(**base_item.model_dump(), stops=stops)

    def get_trip_seat_map(
        self,
        trip_id: int,
        *,
        now: Optional[datetime] = None,
    ) -> PublicTripSeatMapResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        # Free any overdue unpaid reservations on this trip before rendering the seat map
        from src.services.reservation_service import ReservationService

        ReservationService(self.db).expire_overdue_reservations(
            trip_id=trip_id,
            now=ref_now,
        )

        trip = self.repo.get_trip_with_details(trip_id)
        if trip is None or not self._is_trip_publicly_eligible(trip, ref_now):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_TRIP_NOT_FOUND,
            )

        ordered_seats = sorted(trip.seats or [], key=lambda s: s.seat_number)
        available = sum(1 for s in ordered_seats if s.status == TripSeatStatus.DISPONIBLE.value)
        unavailable = sum(1 for s in ordered_seats if s.status == TripSeatStatus.BLOQUEADO.value)
        reserved = sum(1 for s in ordered_seats if s.status == TripSeatStatus.RESERVADO.value)
        sold = sum(1 for s in ordered_seats if s.status == TripSeatStatus.VENDIDO.value)

        return PublicTripSeatMapResponse(
            trip_id=trip.id,
            bus_type=trip.bus.bus_type,
            first_floor_seat_count=trip.bus.first_floor_seat_count,
            total_seats=len(ordered_seats),
            available_seats=available,
            unavailable_seats=unavailable,
            reserved_seats=reserved,
            sold_seats=sold,
            seats=[
                PublicTripSeatItem(
                    seat_number=seat.seat_number,
                    floor=seat.floor,
                    status=seat.status,
                )
                for seat in ordered_seats
            ],
        )
