from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from src.core.datetime_utils import ECUADOR_TZ
from src.core.trips import (
    GENERACION_DIAS_DEFAULT,
    GENERACION_DIAS_MAX,
    GENERACION_DIAS_MIN,
    MOTIVO_BLOQUEO_ASIENTO_MAX_LEN,
    ServiceCategory,
    validate_service_category,
    validate_trip_reason,
)


def parse_input_datetime(value: Any) -> datetime:
    """
    Parses ISO datetime string or datetime instance.
    Naive values are interpreted as Ecuador local time (America/Guayaquil, UTC-5)
    and converted to UTC for storage/domain comparisons.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("La fecha y hora de salida es obligatoria")
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError("Formato de fecha y hora inválido") from exc
    else:
        raise ValueError("Formato de fecha y hora inválido")

    dt = dt.replace(second=0, microsecond=0)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ECUADOR_TZ)
    return dt.astimezone(timezone.utc)


class TripGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frequency_ids: Optional[List[int]] = None
    start_date: Optional[date] = None
    days_count: int = GENERACION_DIAS_DEFAULT
    chain_assignment_mode: Optional[str] = None
    chain_bus_id: Optional[int] = None

    @field_validator("frequency_ids")
    @classmethod
    def _check_frequency_ids(cls, value: Optional[List[int]]) -> Optional[List[int]]:
        if value is not None:
            if len(value) == 0:
                raise ValueError(
                    "Debe seleccionar al menos una frecuencia o enviar null para todas las activas"
                )
            cleaned: List[int] = []
            seen: set[int] = set()
            for item in value:
                if isinstance(item, bool) or item <= 0:
                    raise ValueError("Identificador de frecuencia inválido")
                if item not in seen:
                    seen.add(item)
                    cleaned.append(item)
            return cleaned
        return None

    @field_validator("days_count")
    @classmethod
    def _check_days_count(cls, value: int) -> int:
        if isinstance(value, bool) or value < GENERACION_DIAS_MIN or value > GENERACION_DIAS_MAX:
            raise ValueError(
                f"La cantidad de días debe estar entre {GENERACION_DIAS_MIN} y {GENERACION_DIAS_MAX}"
            )
        return value

    @model_validator(mode="after")
    def _check_chained_assignment(self) -> "TripGenerateRequest":
        if self.chain_assignment_mode is not None:
            mode = self.chain_assignment_mode.strip().upper()
            if mode != "DIRECTA":
                raise ValueError("El modo de asignación encadenada solo admite DIRECTA")
            if self.chain_bus_id is None or self.chain_bus_id <= 0:
                raise ValueError("Debe seleccionar el bus para la asignación directa encadenada")
            self.chain_assignment_mode = mode
        return self


class TripGenerateSkippedItem(BaseModel):
    frequency_id: int
    route_id: int
    local_date: date
    scheduled_at: datetime
    reason_code: str


class TripGenerateRejectedItem(BaseModel):
    frequency_id: int
    route_id: int
    reason_code: str
    message: str


class TripGenerateSummaryResponse(BaseModel):
    generation_batch_id: str
    created_count: int
    created_trip_ids: List[int] = Field(default_factory=list)
    skipped_count: int
    skipped_by_reason: Dict[str, int] = Field(default_factory=dict)
    skipped_items: List[TripGenerateSkippedItem] = Field(default_factory=list)
    rejected_count: int
    rejected_items: List[TripGenerateRejectedItem] = Field(default_factory=list)
    assigned_bus_count: int = 0
    unassigned_bus_count: int = 0


class TripCreateExtra(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_id: int
    departure_at: datetime
    service_category: str = ServiceCategory.NORMAL.value
    surcharge_fare_id: Optional[int] = None
    reason: str
    bus_id: Optional[int] = None
    acknowledge_continuity_warning: StrictBool = False

    @field_validator("route_id")
    @classmethod
    def _check_route(cls, value: int) -> int:
        if isinstance(value, bool) or value <= 0:
            raise ValueError("La ruta es obligatoria")
        return value

    @field_validator("departure_at", mode="before")
    @classmethod
    def _check_departure(cls, value: Any) -> datetime:
        return parse_input_datetime(value)

    @field_validator("service_category", mode="before")
    @classmethod
    def _check_cat(cls, value: Any) -> str:
        return validate_service_category(value)

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class TripCreateRefuerzo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin_trip_id: int
    departure_at: datetime
    service_category: Optional[str] = None
    surcharge_fare_id: Optional[int] = None
    reason: str
    bus_id: Optional[int] = None
    acknowledge_continuity_warning: StrictBool = False

    @field_validator("origin_trip_id")
    @classmethod
    def _check_origin(cls, value: int) -> int:
        if isinstance(value, bool) or value <= 0:
            raise ValueError("El turno de origen es obligatorio")
        return value

    @field_validator("departure_at", mode="before")
    @classmethod
    def _check_departure(cls, value: Any) -> datetime:
        return parse_input_datetime(value)

    @field_validator("service_category", mode="before")
    @classmethod
    def _check_cat(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        return validate_service_category(value)

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class TripUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    departure_at: Optional[datetime] = None
    service_category: Optional[str] = None
    surcharge_fare_id: Optional[int] = None
    clear_surcharge_fare: StrictBool = False
    reason: Optional[str] = None
    acknowledge_continuity_warning: StrictBool = False

    @field_validator("departure_at", mode="before")
    @classmethod
    def _check_departure(cls, value: Any) -> Optional[datetime]:
        if value is None:
            return None
        return parse_input_datetime(value)

    @field_validator("service_category", mode="before")
    @classmethod
    def _check_cat(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        return validate_service_category(value)

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> Optional[str]:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return validate_trip_reason(value, required=True)


class TripResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cooperativa_id: int
    route_id: int
    route_name: Optional[str] = None
    origin_id: Optional[int] = None
    destination_id: Optional[int] = None
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None
    frequency_id: Optional[int] = None
    origin_trip_id: Optional[int] = None
    paired_trip_id: Optional[int] = None
    bus_id: Optional[int] = None
    bus_number: Optional[int] = None
    bus_plate: Optional[str] = None
    bus_seat_count: Optional[int] = None
    original_bus_id: Optional[int] = None
    original_bus_number: Optional[int] = None
    original_bus_plate: Optional[str] = None
    original_bus_seat_count: Optional[int] = None
    departure_at: datetime
    scheduled_at: datetime
    estimated_arrival_at: datetime
    local_date: date
    trip_type: str
    status: str
    stored_status: str
    effective_status: str
    service_category: str
    surcharge_fare_id: Optional[int] = None
    surcharge_fare_name: Optional[str] = None
    surcharge_percentage: Optional[Decimal] = None
    route_current_price: Optional[Decimal] = None
    reason: Optional[str] = None
    affected_cause: Optional[str] = None
    cancel_reason: Optional[str] = None
    generation_batch_id: Optional[str] = None
    active_reservations_count: int = 0
    total_seats: int = 0
    available_seats: int = 0
    blocked_seats: int = 0
    reserved_seats: int = 0
    sold_seats: int = 0
    online_sales_closes_at: datetime
    payment_closes_at: datetime
    direct_sale_only_from_at: datetime
    can_sell_online: bool
    can_sell_at_counter: bool
    can_reserve_unpaid_at_counter: bool
    direct_sale_only_at_counter: bool
    continuity_warnings: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TripListResponse(BaseModel):
    items: List[TripResponse]
    total: int
    cooperativa_is_active: bool = True


# ------------------------------------------------------------------
# DTOs for Group 5 & Group 6 (Bus assignment, seats, lifecycle, contingencies)
# ------------------------------------------------------------------
class EligibleBusCandidateResponse(BaseModel):
    bus_id: int
    bus_number: int
    plate: str
    bus_type: str
    seat_count: int
    active_seats_count: int
    status: str
    logical_location_id: Optional[int] = None
    logical_location_unknown: bool = False
    has_continuity_warning: bool = False
    continuity_warnings: List[str] = Field(default_factory=list)


class EligibleBusListResponse(BaseModel):
    items: List[EligibleBusCandidateResponse]
    suggest_cancel: bool = False


class TripBusAssignManualRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_id: int
    acknowledge_continuity_warning: StrictBool = False


class TripBusBatchDirectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_ids: List[int]
    bus_id: int
    acknowledge_continuity_warning: StrictBool = False

    @field_validator("trip_ids")
    @classmethod
    def _check_ids(cls, value: List[int]) -> List[int]:
        if not value:
            raise ValueError("Debe seleccionar al menos un turno")
        return list(dict.fromkeys(value))


class TripBusBatchRandomRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_ids: List[int]

    @field_validator("trip_ids")
    @classmethod
    def _check_ids(cls, value: List[int]) -> List[int]:
        if not value:
            raise ValueError("Debe seleccionar al menos un turno")
        return list(dict.fromkeys(value))


class TripBatchAssignItemResult(BaseModel):
    trip_id: int
    assigned: bool
    bus_id: Optional[int] = None
    bus_number: Optional[int] = None
    bus_plate: Optional[str] = None
    reason_code: Optional[str] = None
    message: Optional[str] = None
    continuity_warnings: List[str] = Field(default_factory=list)


class TripBatchAssignmentResponse(BaseModel):
    operation_id: str
    assigned_count: int
    unassigned_count: int
    results: List[TripBatchAssignItemResult]


class TripPairLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_trip_id: int


class TripBusReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bus_id: int
    reason: Optional[str] = None
    acknowledge_continuity_warning: StrictBool = False


class TripSeatResponse(BaseModel):
    id: int
    trip_id: int
    seat_number: int
    floor: int
    status: str
    block_reason: Optional[str] = None
    block_origin: Optional[str] = None
    blocked_by_user_id: Optional[int] = None
    blocked_at: Optional[datetime] = None


class TripSeatMapResponse(BaseModel):
    trip_id: int
    bus_id: Optional[int] = None
    bus_type: Optional[str] = None
    first_floor_seat_count: Optional[int] = None
    total_seats: int
    available_seats: int
    blocked_seats: int
    reserved_seats: int
    sold_seats: int
    seats: List[TripSeatResponse]


class TripSeatBlockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        if value is None:
            raise ValueError("El motivo de bloqueo es obligatorio")
        trimmed = str(value).strip()
        if not trimmed or len(trimmed) > MOTIVO_BLOQUEO_ASIENTO_MAX_LEN:
            raise ValueError(
                f"El motivo de bloqueo es obligatorio y no puede superar {MOTIVO_BLOQUEO_ASIENTO_MAX_LEN} caracteres"
            )
        return trimmed


class TripCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class TripBatchCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_ids: List[int]
    reason: str

    @field_validator("trip_ids")
    @classmethod
    def _check_ids(cls, value: List[int]) -> List[int]:
        if not value:
            raise ValueError("Debe seleccionar al menos un turno")
        return list(dict.fromkeys(value))

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class TripBatchCancelItemResult(BaseModel):
    trip_id: int
    cancelled: bool
    message: Optional[str] = None


class TripBatchCancelResponse(BaseModel):
    operation_id: str
    cancelled_count: int
    rejected_count: int
    results: List[TripBatchCancelItemResult]


class TripInterruptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class BusEmergencyDeactivationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str
    confirmation_text: str


class BusEmergencyDeactivationResponse(BaseModel):
    bus_id: int
    bus_number: int
    plate: str
    new_bus_status: str
    interrupted_trip_ids: List[int] = Field(default_factory=list)
    affected_future_trip_count: int = 0
    can_create_rescue: bool = False


class RouteSuspensionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str
    estimated_end_date: Optional[date] = None
    emergency: StrictBool = False
    confirmation_text: Optional[str] = None

    @field_validator("reason", mode="before")
    @classmethod
    def _check_reason(cls, value: Any) -> str:
        validated = validate_trip_reason(value, required=True)
        assert validated is not None
        return validated


class AffectedTripResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str  # REEMPLAZAR_BUS | CAMBIAR_HORARIO | REANUDAR | CANCELAR
    bus_id: Optional[int] = None
    departure_at: Optional[datetime] = None
    reason: Optional[str] = None
    acknowledge_continuity_warning: StrictBool = False

    @field_validator("departure_at", mode="before")
    @classmethod
    def _check_dep(cls, value: Any) -> Optional[datetime]:
        if value is None:
            return None
        return parse_input_datetime(value)


class AffectedTripBatchResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_ids: List[int]
    action: str  # DESPLAZAR_DIAS | CANCELAR
    days_offset: Optional[int] = None
    reason: Optional[str] = None

    @field_validator("trip_ids")
    @classmethod
    def _check_ids(cls, value: List[int]) -> List[int]:
        if not value:
            raise ValueError("Debe seleccionar al menos un turno afectado")
        return list(dict.fromkeys(value))


class AffectedTripBatchItemResult(BaseModel):
    trip_id: int
    resolved: bool
    new_status: Optional[str] = None
    message: Optional[str] = None


class AffectedTripBatchResolveResponse(BaseModel):
    operation_id: str
    resolved_count: int
    rejected_count: int
    results: List[AffectedTripBatchItemResult]
