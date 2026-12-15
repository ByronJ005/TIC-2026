from datetime import date, time, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session, joinedload, selectinload

from src.core.datetime_utils import combine_local
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.route import Route, RouteStop
from src.models.trip import Frequency, Trip


class PublicCatalogRepository:
    """Read-only repository for public cooperative, locality, and trip catalog queries."""

    def __init__(self, db: Session):
        self.db = db

    def list_active_cooperatives(self) -> List[Cooperativa]:
        return (
            self.db.query(Cooperativa)
            .filter(Cooperativa.is_active.is_(True))
            .order_by(Cooperativa.name.asc())
            .all()
        )

    def get_active_cooperative_by_id(self, cooperativa_id: int) -> Optional[Cooperativa]:
        return (
            self.db.query(Cooperativa)
            .filter(
                Cooperativa.id == cooperativa_id,
                Cooperativa.is_active.is_(True),
            )
            .first()
        )

    def list_active_frequencies_by_cooperative(
        self,
        cooperativa_id: int,
    ) -> List[Frequency]:
        return (
            self.db.query(Frequency)
            .join(Route, Frequency.route_id == Route.id)
            .options(
                joinedload(Frequency.route).joinedload(Route.origin),
                joinedload(Frequency.route).joinedload(Route.destination),
            )
            .filter(
                Frequency.cooperativa_id == cooperativa_id,
                Frequency.is_active.is_(True),
                Route.is_active.is_(True),
            )
            .order_by(
                Route.name.asc(),
                Frequency.departure_time.asc(),
                Frequency.start_time.asc(),
                Frequency.id.asc(),
            )
            .all()
        )

    def list_active_localities(self, search: str = "") -> List[Locality]:
        query = self.db.query(Locality).filter(Locality.is_active.is_(True))
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(Locality.name.ilike(term))
        return query.order_by(Locality.name.asc()).all()

    def search_candidate_trips(
        self,
        *,
        origin_id: int,
        destination_id: int,
        travel_date: date,
    ) -> List[Trip]:
        start_utc = combine_local(travel_date, time(0, 0))
        end_exclusive_utc = combine_local(travel_date + timedelta(days=1), time(0, 0))

        return (
            self.db.query(Trip)
            .join(Cooperativa, Trip.cooperativa_id == Cooperativa.id)
            .join(Route, Trip.route_id == Route.id)
            .options(
                joinedload(Trip.cooperativa),
                joinedload(Trip.route).joinedload(Route.origin),
                joinedload(Trip.route).joinedload(Route.destination),
                joinedload(Trip.bus),
                joinedload(Trip.surcharge_fare),
                selectinload(Trip.seats),
            )
            .filter(
                Cooperativa.is_active.is_(True),
                Route.is_active.is_(True),
                Route.origin_id == origin_id,
                Route.destination_id == destination_id,
                Trip.bus_id.isnot(None),
                Trip.departure_at >= start_utc,
                Trip.departure_at < end_exclusive_utc,
            )
            .order_by(Trip.departure_at.asc(), Trip.id.asc())
            .all()
        )

    def get_trip_with_details(self, trip_id: int) -> Optional[Trip]:
        return (
            self.db.query(Trip)
            .options(
                joinedload(Trip.cooperativa),
                joinedload(Trip.route).joinedload(Route.origin),
                joinedload(Trip.route).joinedload(Route.destination),
                joinedload(Trip.route)
                .selectinload(Route.stops)
                .joinedload(RouteStop.locality),
                joinedload(Trip.bus),
                joinedload(Trip.surcharge_fare),
                selectinload(Trip.seats),
            )
            .filter(Trip.id == trip_id)
            .first()
        )
