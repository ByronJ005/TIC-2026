from typing import List

from src.services.trip_guard import (
    ActiveTripsReport,
    BusDeactivationImpact,
    NoopTripReservationGuard,
    TripReservationGuard,
)


class FakeBusGuard:
    def __init__(
        self,
        has_history: bool = False,
        in_progress: bool = False,
        future_trips: int = 0,
        affected_reservations: int = 0,
        reserved_seats: set[int] | None = None,
    ):
        self._has_history = has_history
        self._in_progress = in_progress
        self._future_trips = future_trips
        self._affected_reservations = affected_reservations
        self._reserved_seats = reserved_seats or set()

    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport:
        return ActiveTripsReport()

    def route_has_trip_or_frequency_history(self, route_id: int) -> bool:
        return False

    def get_affected_passengers_for_routes(self, route_ids: List[int]) -> List[int]:
        return []

    def get_affected_passengers_for_fare(self, fare_id: int) -> List[int]:
        return []

    def bus_has_trip_history(self, bus_id: int) -> bool:
        return self._has_history

    def get_bus_deactivation_impact(self, bus_id: int) -> BusDeactivationImpact:
        return BusDeactivationImpact(
            has_in_progress_trip=self._in_progress,
            future_trips_count=self._future_trips,
            affected_reservations_count=self._affected_reservations,
        )

    def seat_has_active_reservations(self, bus_id: int, seat_number: int) -> bool:
        return seat_number in self._reserved_seats


def _consume_guard(guard: TripReservationGuard, bus_id: int) -> tuple[bool, BusDeactivationImpact, bool]:
    return (
        guard.bus_has_trip_history(bus_id),
        guard.get_bus_deactivation_impact(bus_id),
        guard.seat_has_active_reservations(bus_id, 1),
    )


def test_noop_guard_reports_no_bus_or_seat_associations():
    guard = NoopTripReservationGuard()

    has_history, impact, seat_reserved = _consume_guard(guard, bus_id=10)
    assert has_history is False
    assert impact.has_in_progress_trip is False
    assert impact.future_trips_count == 0
    assert impact.affected_reservations_count == 0
    assert impact.has_future_impact is False
    assert seat_reserved is False
    assert guard.route_has_trip_or_frequency_history(route_id=99) is False


def test_injected_fake_guard_reports_simulated_bus_impact():
    fake = FakeBusGuard(
        has_history=True,
        in_progress=False,
        future_trips=3,
        affected_reservations=18,
        reserved_seats={1, 4},
    )
    has_history, impact, seat_1_reserved = _consume_guard(fake, bus_id=5)
    assert has_history is True
    assert impact.has_in_progress_trip is False
    assert impact.future_trips_count == 3
    assert impact.affected_reservations_count == 18
    assert impact.has_future_impact is True
    assert seat_1_reserved is True
    assert fake.seat_has_active_reservations(5, 2) is False
