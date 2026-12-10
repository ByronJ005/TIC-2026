from datetime import date, datetime, time, timedelta
from typing import List, Optional, Sequence, Set

from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from src.core.datetime_utils import as_utc, combine_local, utc_now
from src.core.trips import (
    TripStatus,
    TripType,
    compute_effective_status,
    effective_status_expr,
)
from src.models.bus import Bus
from src.models.trip import Trip


class TripRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, trip_id: int) -> Optional[Trip]:
        return self.db.query(Trip).filter(Trip.id == trip_id).first()

    def get_by_ids_for_cooperativa(
        self,
        trip_ids: Sequence[int],
        cooperativa_id: int,
    ) -> List[Trip]:
        if not trip_ids:
            return []
        return (
            self.db.query(Trip)
            .filter(
                Trip.id.in_(list(trip_ids)),
                Trip.cooperativa_id == cooperativa_id,
            )
            .order_by(Trip.departure_at.asc(), Trip.id.asc())
            .all()
        )

    def list_by_cooperativa(
        self,
        cooperativa_id: int,
        *,
        now: Optional[datetime] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        route_id: Optional[int] = None,
        bus_id: Optional[int] = None,
        bus_search: Optional[str] = None,
        effective_status: Optional[str] = None,
        trip_type: Optional[str] = None,
        service_category: Optional[str] = None,
        frequency_id: Optional[int] = None,
        affected_cause: Optional[str] = None,
    ) -> List[Trip]:
        ref_now = as_utc(now) if now is not None else utc_now()
        query = self.db.query(Trip).filter(Trip.cooperativa_id == cooperativa_id)

        if date_from is not None:
            start_utc = combine_local(date_from, time(0, 0))
            query = query.filter(Trip.departure_at >= start_utc)
        if date_to is not None:
            end_exclusive_utc = combine_local(
                date_to + timedelta(days=1), time(0, 0)
            )
            query = query.filter(Trip.departure_at < end_exclusive_utc)
        if route_id is not None:
            query = query.filter(Trip.route_id == route_id)
        if bus_id is not None:
            query = query.filter(Trip.bus_id == bus_id)
        if bus_search is not None and bus_search.strip():
            term = bus_search.strip()
            query = query.join(Bus, Trip.bus_id == Bus.id)
            if term.isdigit():
                query = query.filter(
                    or_(
                        Bus.bus_number == int(term),
                        func.upper(Bus.plate).contains(term.upper()),
                    )
                )
            else:
                query = query.filter(func.upper(Bus.plate).contains(term.upper()))
        if trip_type is not None:
            query = query.filter(Trip.trip_type == trip_type)
        if service_category is not None:
            query = query.filter(Trip.service_category == service_category)
        if frequency_id is not None:
            query = query.filter(Trip.frequency_id == frequency_id)
        if affected_cause is not None:
            query = query.filter(Trip.affected_cause == affected_cause)
        if effective_status is not None:
            query = query.filter(
                effective_status_expr(Trip, ref_now) == effective_status
            )

        return query.order_by(Trip.departure_at.asc(), Trip.id.asc()).all()

    def get_existing_regular_scheduled_slots(
        self,
        *,
        cooperativa_id: int,
        route_id: int,
        service_category: str,
        min_dt: datetime,
        max_dt: datetime,
    ) -> Set[datetime]:
        rows = (
            self.db.query(Trip.scheduled_at)
            .filter(
                Trip.cooperativa_id == cooperativa_id,
                Trip.route_id == route_id,
                Trip.trip_type == TripType.REGULAR.value,
                Trip.service_category == service_category,
                Trip.scheduled_at >= as_utc(min_dt),
                Trip.scheduled_at <= as_utc(max_dt),
            )
            .all()
        )
        return {as_utc(r[0]) for r in rows if r[0] is not None}  # type: ignore[misc]

    def get_existing_active_regular_departures(
        self,
        *,
        cooperativa_id: int,
        route_id: int,
        service_category: str,
        min_dt: datetime,
        max_dt: datetime,
    ) -> Set[datetime]:
        rows = (
            self.db.query(Trip.departure_at)
            .filter(
                Trip.cooperativa_id == cooperativa_id,
                Trip.route_id == route_id,
                Trip.trip_type == TripType.REGULAR.value,
                Trip.status != TripStatus.CANCELADO.value,
                Trip.service_category == service_category,
                Trip.departure_at >= as_utc(min_dt),
                Trip.departure_at <= as_utc(max_dt),
            )
            .all()
        )
        return {as_utc(r[0]) for r in rows if r[0] is not None}  # type: ignore[misc]

    def exists_active_regular_at_departure(
        self,
        *,
        cooperativa_id: int,
        route_id: int,
        departure_at: datetime,
        service_category: str,
        exclude_trip_id: Optional[int] = None,
    ) -> bool:
        target_utc = as_utc(departure_at)
        candidates = (
            self.db.query(Trip)
            .filter(
                Trip.cooperativa_id == cooperativa_id,
                Trip.route_id == route_id,
                Trip.trip_type == TripType.REGULAR.value,
                Trip.status != TripStatus.CANCELADO.value,
                Trip.service_category == service_category,
            )
            .all()
        )
        for c in candidates:
            if exclude_trip_id is not None and c.id == exclude_trip_id:
                continue
            if as_utc(c.departure_at) == target_utc:
                return True
        return False

    def list_bus_occupying_trips(
        self,
        bus_id: int,
        now: Optional[datetime] = None,
        exclude_trip_ids: Optional[Sequence[int]] = None,
    ) -> List[Trip]:
        ref_now = as_utc(now) if now is not None else utc_now()
        query = self.db.query(Trip).filter(
            Trip.bus_id == bus_id,
            Trip.status.in_(
                [TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value]
            ),
        )
        if exclude_trip_ids:
            query = query.filter(~Trip.id.in_(list(exclude_trip_ids)))
        rows = query.order_by(Trip.departure_at.asc()).all()
        return [
            t
            for t in rows
            if compute_effective_status(t, ref_now)
            in (TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value)
        ]

    def list_bus_trips_for_continuity(
        self,
        bus_id: int,
        now: Optional[datetime] = None,
        exclude_trip_ids: Optional[Sequence[int]] = None,
    ) -> List[Trip]:
        ref_now = as_utc(now) if now is not None else utc_now()
        query = self.db.query(Trip).filter(
            Trip.bus_id == bus_id,
            Trip.status.in_(
                [
                    TripStatus.PROGRAMADO.value,
                    TripStatus.EN_CURSO.value,
                    TripStatus.FINALIZADO.value,
                    TripStatus.INTERRUMPIDO.value,
                ]
            ),
        )
        if exclude_trip_ids:
            query = query.filter(~Trip.id.in_(list(exclude_trip_ids)))
        rows = query.order_by(Trip.departure_at.asc(), Trip.id.asc()).all()
        valid_states = {
            TripStatus.PROGRAMADO.value,
            TripStatus.EN_CURSO.value,
            TripStatus.FINALIZADO.value,
            TripStatus.INTERRUMPIDO.value,
        }
        return [
            t
            for t in rows
            if compute_effective_status(t, ref_now) in valid_states
        ]

    def clear_surcharge_fare_future_trips(
        self,
        fare_id: int,
        cooperativa_id: int,
        now: Optional[datetime] = None,
    ) -> int:
        ref_now = as_utc(now) if now is not None else utc_now()
        res = self.db.execute(
            update(Trip)
            .where(
                Trip.cooperativa_id == cooperativa_id,
                Trip.surcharge_fare_id == fare_id,
                Trip.departure_at > ref_now,
                Trip.status.in_(
                    [
                        TripStatus.PENDIENTE_BUS.value,
                        TripStatus.PROGRAMADO.value,
                        TripStatus.PENDIENTE_REPROGRAMACION.value,
                    ]
                ),
            )
            .values(surcharge_fare_id=None)
        )
        return int(res.rowcount or 0)
