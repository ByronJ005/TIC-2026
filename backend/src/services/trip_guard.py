from typing import List, Protocol
from pydantic import BaseModel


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


class NoopTripReservationGuard:
    """
    Default guard implementation while trips and reservations modules are not yet built.
    Returns empty reports/lists without blocking operations.
    """

    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport:
        return ActiveTripsReport(
            active_trips_count=0,
            active_reservations_count=0,
            affected_user_ids=[],
        )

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


def get_trip_guard() -> TripReservationGuard:
    return NoopTripReservationGuard()
