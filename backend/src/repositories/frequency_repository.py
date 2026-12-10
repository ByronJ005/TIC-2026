from datetime import time
from typing import List, Optional, Sequence

from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.trips import FrequencyMode
from src.models.trip import Frequency, Trip


class FrequencyRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, frequency_id: int) -> Optional[Frequency]:
        return (
            self.db.query(Frequency)
            .filter(Frequency.id == frequency_id)
            .first()
        )

    def list_by_cooperativa(
        self,
        cooperativa_id: int,
        *,
        route_id: Optional[int] = None,
        mode: Optional[str] = None,
        service_category: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> List[Frequency]:
        query = self.db.query(Frequency).filter(
            Frequency.cooperativa_id == cooperativa_id
        )
        if route_id is not None:
            query = query.filter(Frequency.route_id == route_id)
        if mode is not None:
            query = query.filter(Frequency.mode == mode)
        if service_category is not None:
            query = query.filter(Frequency.service_category == service_category)
        if is_active is not None:
            query = query.filter(Frequency.is_active == is_active)

        return query.order_by(Frequency.id.desc()).all()

    def list_active_by_ids_or_all(
        self,
        cooperativa_id: int,
        frequency_ids: Optional[Sequence[int]] = None,
    ) -> List[Frequency]:
        query = self.db.query(Frequency).filter(
            Frequency.cooperativa_id == cooperativa_id,
            Frequency.is_active.is_(True),
        )
        if frequency_ids is not None:
            query = query.filter(Frequency.id.in_(list(frequency_ids)))
        return query.order_by(Frequency.id.asc()).all()

    def exists_identical_active(
        self,
        *,
        cooperativa_id: int,
        route_id: int,
        mode: str,
        departure_time: Optional[time],
        start_time: Optional[time],
        end_time: Optional[time],
        interval_minutes: Optional[int],
        weekdays_mask: int,
        service_category: str,
        exclude_id: Optional[int] = None,
    ) -> bool:
        query = self.db.query(Frequency.id).filter(
            Frequency.cooperativa_id == cooperativa_id,
            Frequency.route_id == route_id,
            Frequency.mode == mode,
            Frequency.weekdays_mask == weekdays_mask,
            Frequency.service_category == service_category,
            Frequency.is_active.is_(True),
        )
        if mode == FrequencyMode.HORA_FIJA.value:
            query = query.filter(Frequency.departure_time == departure_time)
        else:
            query = query.filter(
                Frequency.start_time == start_time,
                Frequency.end_time == end_time,
                Frequency.interval_minutes == interval_minutes,
            )
        if exclude_id is not None:
            query = query.filter(Frequency.id != exclude_id)
        return query.first() is not None

    def has_generated_trips(self, frequency_id: int) -> bool:
        return (
            self.db.query(Trip.id)
            .filter(Trip.frequency_id == frequency_id)
            .first()
            is not None
        )

    def get_generated_trip_frequency_ids(self, frequency_ids: Sequence[int]) -> set[int]:
        if not frequency_ids:
            return set()
        rows = (
            self.db.query(Trip.frequency_id)
            .filter(Trip.frequency_id.in_(list(frequency_ids)))
            .distinct()
            .all()
        )
        return {row[0] for row in rows if row[0] is not None}

    def create(self, frequency: Frequency) -> Frequency:
        self.db.add(frequency)
        self.db.flush()
        return frequency

    def deactivate_for_route(
        self,
        route_id: int,
        cooperativa_id: Optional[int] = None,
    ) -> int:
        stmt = update(Frequency).where(
            Frequency.route_id == route_id,
            Frequency.is_active.is_(True),
        )
        if cooperativa_id is not None:
            stmt = stmt.where(Frequency.cooperativa_id == cooperativa_id)
        res = self.db.execute(stmt.values(is_active=False))
        return int(res.rowcount or 0)

    def clear_surcharge_fare(self, fare_id: int, cooperativa_id: int) -> int:
        res = self.db.execute(
            update(Frequency)
            .where(
                Frequency.cooperativa_id == cooperativa_id,
                Frequency.is_active.is_(True),
                Frequency.surcharge_fare_id == fare_id,
            )
            .values(surcharge_fare_id=None)
        )
        return int(res.rowcount or 0)
