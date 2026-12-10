from datetime import datetime
from typing import Callable, List, Optional, Protocol
from fastapi import Depends
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.core.datetime_utils import utc_now
from src.core.dependencies import get_db
from src.core.trips import TripStatus, compute_effective_status
from src.models.bus import Bus
from src.models.trip import Frequency, Trip


class ActiveTripsReport(BaseModel):
    active_trips_count: int = 0
    active_reservations_count: int = 0
    affected_user_ids: List[int] = []

    @property
    def has_active_trips_or_reservations(self) -> bool:
        return self.active_trips_count > 0 or self.active_reservations_count > 0


class BusDeactivationImpact(BaseModel):
    has_in_progress_trip: bool = False
    future_trips_count: int = 0
    affected_reservations_count: int = 0
    affected_user_ids: List[int] = []

    @property
    def has_future_impact(self) -> bool:
        return self.future_trips_count > 0 or self.affected_reservations_count > 0


class TripReservationGuard(Protocol):
    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport: ...

    def route_has_trip_or_frequency_history(self, route_id: int) -> bool:
        """
        Returns True if the route has ever had any trip or frequency in any status
        (including completed, cancelled, or inactive), permanently locking Origin and Destination.
        """
        ...

    def get_affected_passengers_for_routes(self, route_ids: List[int]) -> List[int]:
        """
        Returns unique user IDs of passengers holding future pending reservations
        (status RESERVADO or CONFIRMADO whose trip has not yet departed) on any of
        the provided route_ids. Excludes users without reservations, CANCELADO or
        EXPIRADO reservations, completed trips, and cooperative administrators.
        """
        ...

    def get_affected_passengers_for_fare(self, fare_id: int) -> List[int]:
        """
        Returns unique user IDs of passengers holding future pending reservations
        (status RESERVADO or CONFIRMADO whose trip has not yet departed) associated
        with the deactivated cooperative fare_id, without cancelling reservations.
        """
        ...

    def bus_has_trip_history(self, bus_id: int) -> bool:
        """
        Returns True if the bus has ever been associated with any trip or reservation
        (including completed or cancelled), which permanently locks its seat structure.
        """
        ...

    def get_bus_deactivation_impact(self, bus_id: int) -> BusDeactivationImpact:
        """
        Reports whether the bus has a trip currently in progress (blocks deactivation)
        or future scheduled trips and active reservations affected by deactivation.
        """
        ...

    def seat_has_active_reservations(self, bus_id: int, seat_number: int) -> bool:
        """
        Returns True if the specified seat holds active future reservations.
        """
        ...

    def count_trip_active_reservations(self, trip_id: int) -> int:
        """
        Returns the number of active reservations (RESERVADO or CONFIRMADO) on the trip.
        """
        ...

    def get_affected_passengers_for_trip(self, trip_id: int) -> List[int]:
        """
        Returns unique user IDs of passengers holding active reservations on the trip.
        """
        ...


class NoopTripReservationGuard:
    """
    No-op guard implementation used when no database session is supplied
    and for reservation-side stubs while the Reservations module is not yet built.
    """

    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport:
        return ActiveTripsReport(
            active_trips_count=0,
            active_reservations_count=0,
            affected_user_ids=[],
        )

    def route_has_trip_or_frequency_history(self, route_id: int) -> bool:
        return False

    def get_affected_passengers_for_routes(self, route_ids: List[int]) -> List[int]:
        return []

    def get_affected_passengers_for_fare(self, fare_id: int) -> List[int]:
        return []

    def bus_has_trip_history(self, bus_id: int) -> bool:
        return False

    def get_bus_deactivation_impact(self, bus_id: int) -> BusDeactivationImpact:
        return BusDeactivationImpact(
            has_in_progress_trip=False,
            future_trips_count=0,
            affected_reservations_count=0,
            affected_user_ids=[],
        )

    def seat_has_active_reservations(self, bus_id: int, seat_number: int) -> bool:
        return False

    def count_trip_active_reservations(self, trip_id: int) -> int:
        return 0

    def get_affected_passengers_for_trip(self, trip_id: int) -> List[int]:
        return []


class DatabaseTripReservationGuard:
    """
    Real TripReservationGuard implementation for Submodule 08 (Turnos).
    Uses effective trip status by Ecuador/UTC clock for all trip checks,
    and delegates reservation queries to NoopTripReservationGuard until Reservations exists.
    """

    def __init__(
        self,
        db: Session,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self._now_provider = now_provider or utc_now
        self._noop_reservations = NoopTripReservationGuard()

    def _now(self) -> datetime:
        return self._now_provider()

    def bus_has_trip_history(self, bus_id: int) -> bool:
        bus_flag = (
            self.db.query(Bus.has_trip_history)
            .filter(Bus.id == bus_id)
            .scalar()
        )
        if bus_flag:
            return True
        trip_exists = (
            self.db.query(Trip.id)
            .filter(or_(Trip.bus_id == bus_id, Trip.original_bus_id == bus_id))
            .first()
        )
        return trip_exists is not None

    def get_bus_deactivation_impact(self, bus_id: int) -> BusDeactivationImpact:
        ref_now = self._now()
        candidate_trips = (
            self.db.query(Trip)
            .filter(
                Trip.bus_id == bus_id,
                Trip.status.in_(
                    [
                        TripStatus.PROGRAMADO.value,
                        TripStatus.EN_CURSO.value,
                    ]
                ),
            )
            .all()
        )
        has_in_progress = False
        future_count = 0
        for trip in candidate_trips:
            eff = compute_effective_status(trip, ref_now)
            if eff == TripStatus.EN_CURSO.value:
                has_in_progress = True
            elif eff == TripStatus.PROGRAMADO.value:
                future_count += 1

        return BusDeactivationImpact(
            has_in_progress_trip=has_in_progress,
            future_trips_count=future_count,
            affected_reservations_count=0,
            affected_user_ids=[],
        )

    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport:
        ref_now = self._now()
        candidate_trips = (
            self.db.query(Trip)
            .filter(
                Trip.route_id == route_id,
                Trip.status.in_(
                    [
                        TripStatus.PENDIENTE_BUS.value,
                        TripStatus.PROGRAMADO.value,
                        TripStatus.PENDIENTE_REPROGRAMACION.value,
                        TripStatus.EN_CURSO.value,
                    ]
                ),
            )
            .all()
        )
        active_statuses = {
            TripStatus.PENDIENTE_BUS.value,
            TripStatus.PROGRAMADO.value,
            TripStatus.PENDIENTE_REPROGRAMACION.value,
            TripStatus.EN_CURSO.value,
        }
        active_count = sum(
            1
            for trip in candidate_trips
            if compute_effective_status(trip, ref_now) in active_statuses
        )
        return ActiveTripsReport(
            active_trips_count=active_count,
            active_reservations_count=0,
            affected_user_ids=[],
        )

    def route_has_trip_or_frequency_history(self, route_id: int) -> bool:
        has_trip = (
            self.db.query(Trip.id).filter(Trip.route_id == route_id).first()
            is not None
        )
        if has_trip:
            return True
        has_freq = (
            self.db.query(Frequency.id)
            .filter(Frequency.route_id == route_id)
            .first()
            is not None
        )
        return has_freq

    def get_affected_passengers_for_routes(self, route_ids: List[int]) -> List[int]:
        return self._noop_reservations.get_affected_passengers_for_routes(route_ids)

    def get_affected_passengers_for_fare(self, fare_id: int) -> List[int]:
        return self._noop_reservations.get_affected_passengers_for_fare(fare_id)

    def seat_has_active_reservations(self, bus_id: int, seat_number: int) -> bool:
        return self._noop_reservations.seat_has_active_reservations(bus_id, seat_number)

    def count_trip_active_reservations(self, trip_id: int) -> int:
        return self._noop_reservations.count_trip_active_reservations(trip_id)

    def get_affected_passengers_for_trip(self, trip_id: int) -> List[int]:
        return self._noop_reservations.get_affected_passengers_for_trip(trip_id)


def get_trip_guard(db: Session = Depends(get_db)) -> TripReservationGuard:
    return DatabaseTripReservationGuard(db)
