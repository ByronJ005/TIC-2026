from datetime import date, datetime, time, timezone

from src.core.datetime_utils import (
    ECUADOR_TZ,
    as_utc,
    combine_local,
    compute_estimated_arrival,
    ecuador_local_date,
    ecuador_today,
    to_ecuador,
)


def test_combine_local_and_ecuador_conversion():
    # 2026-12-10 08:00 in Ecuador (UTC-5) == 2026-12-10 13:00 UTC
    utc_dt = combine_local(date(2026, 12, 10), time(8, 0))
    assert utc_dt.tzinfo == timezone.utc
    assert utc_dt == datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)

    ec_dt = to_ecuador(utc_dt)
    assert ec_dt.tzinfo == ECUADOR_TZ
    assert ec_dt.date() == date(2026, 12, 10)
    assert ec_dt.hour == 8
    assert ec_dt.minute == 0


def test_sqlite_naive_utc_handling():
    naive_utc = datetime(2026, 12, 11, 3, 30)  # 03:30 UTC -> 22:30 prev day in Ecuador
    aware = as_utc(naive_utc)
    assert aware == datetime(2026, 12, 11, 3, 30, tzinfo=timezone.utc)
    assert ecuador_local_date(naive_utc) == date(2026, 12, 10)
    assert ecuador_today(naive_utc) == date(2026, 12, 10)


def test_arrival_crossing_midnight_in_ecuador():
    # Departs 22:00 Ecuador on Dec 10 -> 6 hours (360 min) -> arrives 04:00 Ecuador on Dec 11
    dep_utc = combine_local(date(2026, 12, 10), time(22, 0))
    arr_utc = compute_estimated_arrival(dep_utc, 360)

    arr_ec = to_ecuador(arr_utc)
    assert arr_ec.date() == date(2026, 12, 11)
    assert arr_ec.hour == 4
    assert arr_ec.minute == 0
    assert arr_utc > dep_utc
