from datetime import date, time
from types import SimpleNamespace

from src.core.datetime_utils import combine_local
from src.core.trips import (
    FrequencyMode,
    SKIP_EN_CIERRE_DE_VENTA,
    SKIP_HORA_PASADA,
    weekdays_to_mask,
)
from src.services.frequency_expander import (
    compute_effective_dates,
    expand_daily_times,
    expand_frequency_slots,
)


def test_validity_intersection_3_days_out_of_30():
    # Frequency expires in 3 days (Dec 10, 11, 12 inclusive) -> requesting 30 days yields only 3 dates
    dates = compute_effective_dates(
        start_date=date(2026, 12, 10),
        days_count=30,
        valid_from=date(2026, 12, 10),
        valid_until=date(2026, 12, 12),
        weekdays_mask=weekdays_to_mask([1, 2, 3, 4, 5, 6, 7]),
    )
    assert dates == [date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 12)]


def test_interval_daily_expansion_inclusive():
    times = expand_daily_times(
        FrequencyMode.INTERVALO.value,
        None,
        time(5, 0),
        time(21, 0),
        15,
    )
    assert len(times) == 65
    assert times[0] == time(5, 0)
    assert times[-1] == time(21, 0)


def test_today_at_1000_skips_past_and_online_cutoff():
    # Today Dec 10 at 10:00 Ecuador; frequency from 09:00 to 11:00 every 15 min:
    # 09:00..10:00 -> HORA_PASADA (5 slots)
    # 10:15, 10:30 -> EN_CIERRE_DE_VENTA (2 slots, since 10:30 - 30m == 10:00 <= now)
    # 10:45, 11:00 -> candidate_slots (2 slots)
    freq = SimpleNamespace(
        id=7,
        mode=FrequencyMode.INTERVALO.value,
        departure_time=None,
        start_time=time(9, 0),
        end_time=time(11, 0),
        interval_minutes=15,
        weekdays_mask=127,
        valid_from=date(2026, 12, 10),
        valid_until=None,
    )
    now_utc = combine_local(date(2026, 12, 10), time(10, 0))
    res = expand_frequency_slots(freq, date(2026, 12, 10), 1, now_utc)

    by_time = {
        s.scheduled_at: s.reason_code for s in res.skipped_slots
    }
    assert by_time[combine_local(date(2026, 12, 10), time(9, 0))] == SKIP_HORA_PASADA
    assert by_time[combine_local(date(2026, 12, 10), time(10, 15))] == SKIP_EN_CIERRE_DE_VENTA
    assert combine_local(date(2026, 12, 10), time(11, 0)) in res.candidate_slots
    assert combine_local(date(2026, 12, 10), time(10, 45)) in res.candidate_slots
