from datetime import time
from decimal import Decimal

import pytest

from data.catalogs.loja_catalog import CORRIDORS, OPERATORS
from data.support.loja_schedule import DAY, LAYOVER, parse_schedule, rotations
from src.core.pricing import round_up_to_step, validate_price
from src.core.trips import time_to_minutes


def test_distinct_national_destinations_and_owners():
    cities = [spec.city for spec in CORRIDORS]
    assert len(set(cities)) == len(cities) == 24
    assert cities.count("Quito") == 1 and "Piura" not in cities
    for spec in CORRIDORS:
        assert set(spec.departures) <= OPERATORS.keys() - {2}
        if spec.owner:
            assert set(spec.departures) == {spec.owner}
        price = Decimal(spec.fare)
        assert price <= validate_price(round_up_to_step(price)) < price + Decimal("0.05")


@pytest.mark.parametrize("spec", CORRIDORS, ids=lambda spec: spec.city)
def test_bus_can_return_before_next_departure(spec):
    for timetable in spec.departures.values():
        plans = [parse_schedule(token) for token in timetable.split()]
        buses = rotations(plans, spec.minutes)
        events = {}
        for plan in plans:
            inbound = plan.reverse(spec.minutes)
            for start, end in zip(plan.times(), inbound.times(), strict=True):
                group = events.setdefault(buses[start], [])
                group.extend([(time_to_minutes(start), "Loja"), (time_to_minutes(end), spec.city)])
        for group in events.values():
            group.sort()
            group.append((group[0][0] + DAY, group[0][1]))
            for (previous, origin), (current, next_origin) in zip(group, group[1:]):
                assert origin != next_origin
                assert current - previous >= spec.minutes + LAYOVER


def test_quitumbe_return_rolls_over_midnight():
    assert parse_schedule("22:30").reverse(690).start == time(10, 30)


def test_duplicate_departures_rejected():
    with pytest.raises(ValueError, match="repetido"):
        rotations([parse_schedule("08:00-09:00/30"), parse_schedule("08:30")], 60)
