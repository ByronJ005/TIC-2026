from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

ECUADOR_TZ = timezone(timedelta(hours=-5), name="America/Guayaquil")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """
    Treats naive datetimes (SQLite drops tzinfo) as UTC so comparisons
    behave the same on PostgreSQL and in tests.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def to_ecuador(value: datetime) -> datetime:
    """Converts any aware or naive-UTC datetime to Ecuador local time (UTC-5)."""
    utc_val = as_utc(value)
    assert utc_val is not None
    return utc_val.astimezone(ECUADOR_TZ)


def ecuador_now() -> datetime:
    return to_ecuador(utc_now())


def ecuador_today(now: Optional[datetime] = None) -> date:
    ref = now if now is not None else utc_now()
    return to_ecuador(ref).date()


def ecuador_local_date(value: datetime) -> date:
    return to_ecuador(value).date()


def combine_local(local_date: date, local_time: time) -> datetime:
    """
    Combines a local Ecuador date and HH:MM time (America/Guayaquil, UTC-5)
    and returns a UTC-aware datetime suitable for persistence.
    """
    clean_time = time(
        hour=local_time.hour,
        minute=local_time.minute,
        second=local_time.second,
        microsecond=0,
    )
    local_dt = datetime.combine(local_date, clean_time, tzinfo=ECUADOR_TZ)
    return local_dt.astimezone(timezone.utc)


def compute_estimated_arrival(
    departure_at: datetime,
    estimated_time_minutes: int,
) -> datetime:
    """
    Computes full arrival datetime in UTC, preserving correct date across midnight
    in Ecuador time.
    """
    utc_dep = as_utc(departure_at)
    assert utc_dep is not None
    return utc_dep + timedelta(minutes=int(estimated_time_minutes))
