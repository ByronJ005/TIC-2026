from datetime import date, time
from decimal import Decimal

from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.trips import (
    FrequencyMode,
    ServiceCategory,
    TripStatus,
    TripType,
)
from src.models import (
    Bus,
    BusStatus,
    BusType,
    Cooperativa,
    Frequency,
    Locality,
    Route,
    Trip,
)
from src.services.trip_guard import DatabaseTripReservationGuard, get_trip_guard


def _setup_entities(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1190000000001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop, l1, l2])
    db_session.flush()

    r1 = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r2 = Route(
        cooperativa_id=coop.id,
        origin_id=l2.id,
        destination_id=l1.id,
        name="Cuenca - Loja",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    b1 = Bus(
        cooperativa_id=coop.id,
        bus_number=1,
        plate="LAA-1001",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        status=BusStatus.EN_SERVICIO.value,
    )
    db_session.add_all([r1, r2, b1])
    db_session.commit()
    return coop, r1, r2, b1


def test_database_guard_bus_history_and_effective_deactivation_impact(db_session):
    coop, r1, _, b1 = _setup_entities(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(9, 0))
    guard = DatabaseTripReservationGuard(db_session, now_provider=lambda: fixed_now)

    assert guard.bus_has_trip_history(b1.id) is False
    impact_empty = guard.get_bus_deactivation_impact(b1.id)
    assert impact_empty.has_in_progress_trip is False
    assert impact_empty.future_trips_count == 0

    # Add a trip stored as PROGRAMADO from 08:00 to 12:00 (so at 09:00 effective status is EN_CURSO!)
    # and a future PROGRAMADO trip at 15:00
    dep_in_progress = combine_local(date(2026, 12, 10), time(8, 0))
    dep_future = combine_local(date(2026, 12, 10), time(15, 0))

    t_current = Trip(
        cooperativa_id=coop.id,
        route_id=r1.id,
        bus_id=b1.id,
        original_bus_id=b1.id,
        departure_at=dep_in_progress,
        scheduled_at=dep_in_progress,
        estimated_arrival_at=compute_estimated_arrival(dep_in_progress, 240),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_future = Trip(
        cooperativa_id=coop.id,
        route_id=r1.id,
        bus_id=b1.id,
        original_bus_id=b1.id,
        departure_at=dep_future,
        scheduled_at=dep_future,
        estimated_arrival_at=compute_estimated_arrival(dep_future, 240),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([t_current, t_future])
    db_session.commit()

    assert guard.bus_has_trip_history(b1.id) is True
    impact = guard.get_bus_deactivation_impact(b1.id)
    assert impact.has_in_progress_trip is True
    assert impact.future_trips_count == 1
    assert impact.affected_reservations_count == 0

    # Even if trips are cancelled, bus_has_trip_history stays True
    t_current.status = TripStatus.CANCELADO.value
    t_future.status = TripStatus.CANCELADO.value
    db_session.commit()
    assert guard.bus_has_trip_history(b1.id) is True


def test_database_guard_route_history_and_reservations_noop(db_session):
    coop, r1, r2, _ = _setup_entities(db_session)
    fixed_now = combine_local(date(2026, 12, 15), time(12, 0))
    guard = DatabaseTripReservationGuard(db_session, now_provider=lambda: fixed_now)

    assert isinstance(get_trip_guard(db_session), DatabaseTripReservationGuard)
    assert guard.route_has_trip_or_frequency_history(r1.id) is False
    assert guard.route_has_trip_or_frequency_history(r2.id) is False

    # r1 has only a past completed/cancelled trip -> active_trips_count == 0, but history == True!
    past_dep = combine_local(date(2026, 12, 10), time(8, 0))
    t_past = Trip(
        cooperativa_id=coop.id,
        route_id=r1.id,
        departure_at=past_dep,
        scheduled_at=past_dep,
        estimated_arrival_at=compute_estimated_arrival(past_dep, 240),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.CANCELADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # r2 has only an INACTIVA frequency -> history == True!
    f_inactive = Frequency(
        cooperativa_id=coop.id,
        route_id=r2.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(20, 0),
        weekdays_mask=127,
        valid_from=date(2026, 12, 1),
        service_category=ServiceCategory.NORMAL.value,
        is_active=False,
    )
    db_session.add_all([t_past, f_inactive])
    db_session.commit()

    assert guard.check_active_trips_or_reservations(r1.id).active_trips_count == 0
    assert guard.route_has_trip_or_frequency_history(r1.id) is True
    assert guard.route_has_trip_or_frequency_history(r2.id) is True

    # Reservation methods still return empty/False
    assert guard.get_affected_passengers_for_routes([r1.id, r2.id]) == []
    assert guard.get_affected_passengers_for_fare(1) == []
    assert guard.seat_has_active_reservations(1, 1) is False
