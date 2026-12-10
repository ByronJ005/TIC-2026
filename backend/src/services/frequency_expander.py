from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import List, Optional

from src.core.datetime_utils import as_utc, combine_local, ecuador_today
from src.core.trips import (
    CIERRE_VENTA_ONLINE_MINUTOS,
    FrequencyMode,
    SKIP_EN_CIERRE_DE_VENTA,
    SKIP_HORA_PASADA,
    minutes_to_time,
    time_to_minutes,
)
from src.models.trip import Frequency


@dataclass(frozen=True)
class SkippedSlotInfo:
    frequency_id: int
    local_date: date
    scheduled_at: datetime
    reason_code: str


@dataclass(frozen=True)
class ExpandedFrequencyResult:
    candidate_slots: List[datetime]
    skipped_slots: List[SkippedSlotInfo]


def expand_daily_times(
    mode: str,
    departure_time: Optional[time],
    start_time: Optional[time],
    end_time: Optional[time],
    interval_minutes: Optional[int],
) -> List[time]:
    if mode == FrequencyMode.HORA_FIJA.value:
        return [departure_time] if departure_time is not None else []
    if start_time is None or end_time is None or not interval_minutes:
        return []
    start_min = time_to_minutes(start_time)
    end_min = time_to_minutes(end_time)
    if end_min < start_min:
        return []
    return [
        minutes_to_time(total_min)
        for total_min in range(start_min, end_min + 1, interval_minutes)
    ]


def compute_effective_dates(
    start_date: date,
    days_count: int,
    valid_from: date,
    valid_until: Optional[date],
    weekdays_mask: int,
) -> List[date]:
    if days_count <= 0:
        return []
    end_date = start_date + timedelta(days=days_count - 1)
    effective_start = max(start_date, valid_from)
    effective_end = min(end_date, valid_until) if valid_until is not None else end_date
    if effective_end < effective_start:
        return []

    dates: List[date] = []
    cursor = effective_start
    while cursor <= effective_end:
        bit = 1 << (cursor.isoweekday() - 1)
        if weekdays_mask & bit:
            dates.append(cursor)
        cursor += timedelta(days=1)
    return dates


def expand_frequency_slots(
    frequency: Frequency,
    start_date: date,
    days_count: int,
    now_utc: datetime,
) -> ExpandedFrequencyResult:
    ref_now = as_utc(now_utc)
    assert ref_now is not None
    today_ec = ecuador_today(ref_now)
    online_cutoff_delta = timedelta(minutes=CIERRE_VENTA_ONLINE_MINUTOS)

    effective_dates = compute_effective_dates(
        start_date=start_date,
        days_count=days_count,
        valid_from=frequency.valid_from,
        valid_until=frequency.valid_until,
        weekdays_mask=frequency.weekdays_mask,
    )
    daily_times = expand_daily_times(
        mode=frequency.mode,
        departure_time=frequency.departure_time,
        start_time=frequency.start_time,
        end_time=frequency.end_time,
        interval_minutes=frequency.interval_minutes,
    )

    candidates: List[datetime] = []
    skipped: List[SkippedSlotInfo] = []

    for d in effective_dates:
        is_today = d == today_ec
        for t in daily_times:
            slot_utc = combine_local(d, t)
            if is_today:
                if slot_utc <= ref_now:
                    skipped.append(
                        SkippedSlotInfo(
                            frequency_id=frequency.id,
                            local_date=d,
                            scheduled_at=slot_utc,
                            reason_code=SKIP_HORA_PASADA,
                        )
                    )
                    continue
                if (slot_utc - online_cutoff_delta) <= ref_now:
                    skipped.append(
                        SkippedSlotInfo(
                            frequency_id=frequency.id,
                            local_date=d,
                            scheduled_at=slot_utc,
                            reason_code=SKIP_EN_CIERRE_DE_VENTA,
                        )
                    )
                    continue
            candidates.append(slot_utc)

    return ExpandedFrequencyResult(candidate_slots=candidates, skipped_slots=skipped)
