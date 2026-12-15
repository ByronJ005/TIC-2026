from dataclasses import dataclass
from datetime import time

from src.core.trips import MARGEN_MINUTOS, minutes_to_time, time_to_minutes, validate_frequency_schedule
from src.services.frequency_expander import expand_daily_times

DAY = 24 * 60
LAYOVER = max(30, MARGEN_MINUTOS)


@dataclass(frozen=True)
class Schedule:
    start: time
    end: time | None = None
    interval: int | None = None
    category: str = "NORMAL"

    @property
    def fields(self) -> dict:
        mode = "INTERVALO" if self.interval else "HORA_FIJA"
        departure, start, end, interval = validate_frequency_schedule(
            mode, None if self.interval else self.start, self.start if self.interval else None,
            self.end, self.interval)
        return dict(mode=mode, departure_time=departure, start_time=start, end_time=end,
                    interval_minutes=interval)

    def times(self) -> list[time]:
        return expand_daily_times(**self.fields)

    def reverse(self, minutes: int) -> "Schedule":
        def shift(t: time) -> time:
            return minutes_to_time((time_to_minutes(t) + minutes + LAYOVER) % DAY)
        return Schedule(shift(self.start), shift(self.end) if self.end else None,
                        self.interval, self.category)


def parse_schedule(token: str) -> Schedule:
    if "/" in token:
        window, interval = token.split("/")
        start, end = window.split("-")
        return Schedule(time.fromisoformat(start), time.fromisoformat(end), int(interval))
    return Schedule(time.fromisoformat(token.rstrip("*")),
                    category="VIP" if token.endswith("*") else "NORMAL")


def rotations(schedules: list[Schedule], duration: int) -> dict[time, int]:
    """Cada unidad regresa a Loja antes de su siguiente salida, incluso al cambiar de día."""
    cycle = 2 * (duration + LAYOVER)
    if cycle > DAY:
        raise ValueError("La rotación excede un día")
    groups: list[list[int]] = []
    allocation = {}
    for departure in sorted(t for schedule in schedules for t in schedule.times()):
        if departure in allocation:
            raise ValueError(f"Horario repetido: {departure}")
        minute = time_to_minutes(departure)
        for index, group in enumerate(groups):
            if group[-1] + cycle <= minute and minute + cycle <= group[0] + DAY:
                group.append(minute)
                break
        else:
            index = len(groups)
            groups.append([minute])
        allocation[departure] = index
    return allocation
