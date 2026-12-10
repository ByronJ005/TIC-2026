from datetime import date, time
from pydantic import ValidationError
import pytest

from src.core.trips import (
    FrequencyMode,
    estimate_daily_departures,
    mask_to_weekdays,
    validate_frequency_validity,
    weekdays_to_mask,
)
from src.schemas.frequency_schemas import FrequencyCreate


def test_fixed_and_interval_valid_frequencies_and_daily_count():
    fixed = FrequencyCreate(
        route_id=1,
        mode="HORA_FIJA",
        departure_time="20:00",
        weekdays=[1, 2, 3, 4, 5, 6, 7],
        valid_from=date(2026, 12, 10),
        service_category="NORMAL",
    )
    assert fixed.departure_time == time(20, 0)
    assert estimate_daily_departures(fixed.mode) == 1

    interval = FrequencyCreate(
        route_id=1,
        mode="INTERVALO",
        start_time="05:00",
        end_time="21:00",
        interval_minutes=15,
        weekdays=[7, 1, 1, 3],
        valid_from=date(2026, 12, 10),
        valid_until=date(2026, 12, 31),
        service_category="VIP",
    )
    assert interval.weekdays == [1, 3, 7]
    mask = weekdays_to_mask(interval.weekdays)
    assert mask_to_weekdays(mask) == [1, 3, 7]
    # 05:00 to 21:00 inclusive every 15 min == 65 daily departures (CA-142)
    assert (
        estimate_daily_departures(
            FrequencyMode.INTERVALO.value,
            interval.start_time,
            interval.end_time,
            interval.interval_minutes,
        )
        == 65
    )


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        # Interval not multiple of 5
        dict(
            route_id=1,
            mode="INTERVALO",
            start_time="06:00",
            end_time="10:00",
            interval_minutes=12,
            weekdays=[1],
            valid_from=date(2026, 12, 10),
        ),
        # Interval below 10
        dict(
            route_id=1,
            mode="INTERVALO",
            start_time="06:00",
            end_time="10:00",
            interval_minutes=5,
            weekdays=[1],
            valid_from=date(2026, 12, 10),
        ),
        # Interval above 120
        dict(
            route_id=1,
            mode="INTERVALO",
            start_time="06:00",
            end_time="12:00",
            interval_minutes=125,
            weekdays=[1],
            valid_from=date(2026, 12, 10),
        ),
        # end_time < start_time + interval (fewer than 2 departures)
        dict(
            route_id=1,
            mode="INTERVALO",
            start_time="08:00",
            end_time="08:20",
            interval_minutes=30,
            weekdays=[1],
            valid_from=date(2026, 12, 10),
        ),
        # HORA_FIJA with interval fields
        dict(
            route_id=1,
            mode="HORA_FIJA",
            departure_time="08:00",
            interval_minutes=15,
            weekdays=[1],
            valid_from=date(2026, 12, 10),
        ),
        # Empty weekdays
        dict(
            route_id=1,
            mode="HORA_FIJA",
            departure_time="08:00",
            weekdays=[],
            valid_from=date(2026, 12, 10),
        ),
        # Invalid weekday number
        dict(
            route_id=1,
            mode="HORA_FIJA",
            departure_time="08:00",
            weekdays=[0, 8],
            valid_from=date(2026, 12, 10),
        ),
        # valid_until < valid_from
        dict(
            route_id=1,
            mode="HORA_FIJA",
            departure_time="08:00",
            weekdays=[1],
            valid_from=date(2026, 12, 15),
            valid_until=date(2026, 12, 10),
        ),
        # Invalid category
        dict(
            route_id=1,
            mode="HORA_FIJA",
            departure_time="08:00",
            weekdays=[1],
            valid_from=date(2026, 12, 10),
            service_category="LUXURY",
        ),
    ],
)
def test_invalid_frequency_inputs_rejected(bad_kwargs):
    with pytest.raises(ValidationError):
        FrequencyCreate(**bad_kwargs)


def test_valid_from_past_on_create_rejected():
    with pytest.raises(ValueError):
        validate_frequency_validity(
            valid_from=date(2026, 12, 9),
            valid_until=None,
            is_create=True,
            today_ecuador=date(2026, 12, 10),
        )
