from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, StrictBool, field_validator, model_validator

from src.core.buses import (
    BUS_TYPE_ESTANDAR,
    validate_batch_limits,
    validate_bus_number,
    validate_bus_status,
    validate_bus_type,
    validate_optional_brand,
    validate_optional_manufacture_year,
    validate_plate,
    validate_seat_structure,
)


class BusCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_number: int
    plate: str
    bus_type: str
    seat_count: int
    first_floor_seat_count: Optional[int] = None
    brand: Optional[str] = None
    manufacture_year: Optional[int] = None

    @field_validator("bus_number", mode="before")
    @classmethod
    def _check_bus_number(cls, value: Any) -> int:
        return validate_bus_number(value)

    @field_validator("plate", mode="before")
    @classmethod
    def _check_plate(cls, value: Any) -> str:
        return validate_plate(value)

    @field_validator("bus_type", mode="before")
    @classmethod
    def _check_bus_type(cls, value: Any) -> str:
        return validate_bus_type(value)

    @field_validator("brand", mode="before")
    @classmethod
    def _check_brand(cls, value: Any) -> Optional[str]:
        return validate_optional_brand(value)

    @field_validator("manufacture_year", mode="before")
    @classmethod
    def _check_year(cls, value: Any) -> Optional[int]:
        return validate_optional_manufacture_year(value)

    @model_validator(mode="after")
    def _check_structure(self) -> "BusCreate":
        total, first_floor = validate_seat_structure(
            self.bus_type,
            self.seat_count,
            self.first_floor_seat_count,
        )
        self.seat_count = total
        self.first_floor_seat_count = first_floor
        return self


class BusBatchRowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_number: Any = None
    plate: Optional[str] = None
    bus_type: Optional[str] = None
    seat_count: Any = None
    first_floor_seat_count: Any = None
    brand: Optional[str] = None
    manufacture_year: Any = None


class BusBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    initial_bus_number: Optional[int] = None
    items: List[BusBatchRowInput]

    @field_validator("initial_bus_number", mode="before")
    @classmethod
    def _check_initial_number(cls, value: Any) -> Optional[int]:
        if value is None:
            return None
        return validate_bus_number(value)

    @model_validator(mode="after")
    def _check_limits(self) -> "BusBatchCreate":
        validate_batch_limits(len(self.items), self.initial_bus_number)
        return self


class BusBatchRowError(BaseModel):
    row_index: int
    errors: Dict[str, str]


class BusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_number: int
    plate: str
    brand: Optional[str] = None
    manufacture_year: Optional[int] = None
    bus_type: Optional[str] = None
    seat_count: Optional[int] = None
    first_floor_seat_count: Optional[int] = None

    @field_validator("bus_number", mode="before")
    @classmethod
    def _check_bus_number(cls, value: Any) -> int:
        return validate_bus_number(value)

    @field_validator("plate", mode="before")
    @classmethod
    def _check_plate(cls, value: Any) -> str:
        return validate_plate(value)

    @field_validator("brand", mode="before")
    @classmethod
    def _check_brand(cls, value: Any) -> Optional[str]:
        return validate_optional_brand(value)

    @field_validator("manufacture_year", mode="before")
    @classmethod
    def _check_year(cls, value: Any) -> Optional[int]:
        return validate_optional_manufacture_year(value)

    @field_validator("bus_type", mode="before")
    @classmethod
    def _check_optional_bus_type(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        return validate_bus_type(value)

    @model_validator(mode="after")
    def _normalize_estandar_floor(self) -> "BusUpdate":
        if (
            self.bus_type == BUS_TYPE_ESTANDAR
            and "first_floor_seat_count" not in self.model_fields_set
        ):
            self.first_floor_seat_count = None
        return self


class BusStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def _check_status(cls, value: Any) -> Optional[str]:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return validate_bus_status(value)


class BusSeatStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class BusSeatResponse(BaseModel):
    id: int
    bus_id: int
    seat_number: int
    floor: int
    is_active: bool


class BusResponse(BaseModel):
    id: int
    cooperativa_id: int
    bus_number: int
    plate: str
    bus_type: str
    seat_count: int
    first_floor_seat_count: Optional[int] = None
    active_seats_count: int
    brand: Optional[str] = None
    manufacture_year: Optional[int] = None
    status: str
    structure_locked: bool
    created_at: datetime
    updated_at: datetime


class BusListResponse(BaseModel):
    items: List[BusResponse]
    total: int
    cooperativa_is_active: bool = True


class BusBatchCreatedResponse(BaseModel):
    operation_id: str
    created_count: int
    items: List[BusResponse]


class BusSeatMapResponse(BaseModel):
    bus_id: int
    bus_number: int
    plate: str
    bus_type: str
    seat_count: int
    first_floor_seat_count: Optional[int] = None
    active_seats_count: int
    min_active_seats: int
    seats: List[BusSeatResponse]


class BusDeactivationImpactResponse(BaseModel):
    bus_id: int
    can_deactivate: bool
    has_in_progress_trip: bool
    future_trips_count: int
    affected_reservations_count: int
