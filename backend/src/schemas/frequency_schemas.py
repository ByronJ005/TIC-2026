from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, StrictBool, field_validator, model_validator

from src.core.trips import (
    ServiceCategory,
    parse_hhmm_time,
    validate_frequency_mode,
    validate_frequency_schedule,
    validate_frequency_validity,
    validate_interval_minutes,
    validate_service_category,
    validate_weekdays,
)


class _FrequencyBaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: int
    mode: str
    departure_time: Optional[time] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    interval_minutes: Optional[int] = None
    weekdays: List[int]
    valid_from: date
    valid_until: Optional[date] = None
    service_category: str = ServiceCategory.NORMAL.value
    surcharge_fare_id: Optional[int] = None

    @field_validator("route_id")
    @classmethod
    def _check_route_id(cls, value: int) -> int:
        if isinstance(value, bool) or value <= 0:
            raise ValueError("La ruta es obligatoria")
        return value

    @field_validator("mode", mode="before")
    @classmethod
    def _check_mode(cls, value: Any) -> str:
        return validate_frequency_mode(value)

    @field_validator("departure_time", "start_time", "end_time", mode="before")
    @classmethod
    def _check_times(cls, value: Any) -> Optional[time]:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return parse_hhmm_time(value)

    @field_validator("interval_minutes", mode="before")
    @classmethod
    def _check_interval(cls, value: Any) -> Optional[int]:
        if value is None:
            return None
        return validate_interval_minutes(value)

    @field_validator("weekdays", mode="before")
    @classmethod
    def _check_weekdays(cls, value: Any) -> List[int]:
        return validate_weekdays(value)

    @field_validator("service_category", mode="before")
    @classmethod
    def _check_category(cls, value: Any) -> str:
        return validate_service_category(value)

    @field_validator("surcharge_fare_id")
    @classmethod
    def _check_surcharge_fare_id(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and (isinstance(value, bool) or value <= 0):
            raise ValueError("La tarifa de recargo seleccionada no es válida")
        return value

    @model_validator(mode="after")
    def _check_schedule_and_validity(self) -> "_FrequencyBaseInput":
        dep, start, end, interval = validate_frequency_schedule(
            self.mode,
            self.departure_time,
            self.start_time,
            self.end_time,
            self.interval_minutes,
        )
        self.departure_time = dep
        self.start_time = start
        self.end_time = end
        self.interval_minutes = interval
        validate_frequency_validity(self.valid_from, self.valid_until)
        return self


class FrequencyCreate(_FrequencyBaseInput):
    pass


class FrequencyUpdate(_FrequencyBaseInput):
    pass


class FrequencyStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class FrequencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cooperativa_id: int
    route_id: int
    route_name: Optional[str] = None
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None
    mode: str
    departure_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    interval_minutes: Optional[int] = None
    weekdays: List[int]
    valid_from: date
    valid_until: Optional[date] = None
    service_category: str
    surcharge_fare_id: Optional[int] = None
    surcharge_fare_name: Optional[str] = None
    surcharge_percentage: Optional[Decimal] = None
    is_active: bool
    status: str
    estimated_daily_departures: int
    route_locked: bool = False
    created_at: datetime
    updated_at: datetime


class FrequencyListResponse(BaseModel):
    items: List[FrequencyResponse]
    total: int
    cooperativa_is_active: bool = True
