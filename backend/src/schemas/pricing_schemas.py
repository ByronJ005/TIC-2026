from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from src.core.pricing import (
    ERROR_FARE_TYPE_INVALID,
    VALID_FARE_ADJUSTMENT_TYPES,
    validate_adjustment_percentage,
    validate_fare_name,
    validate_fare_percentage,
    validate_optional_conditions,
    validate_optional_reason,
    validate_price,
)


class PriceFixedRequest(BaseModel):
    price: Decimal
    reason: Optional[str] = None

    @field_validator("price", mode="before")
    @classmethod
    def check_price(cls, v: object) -> Decimal:
        return validate_price(v)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_reason(v)


class AdjustmentPreviewRequest(BaseModel):
    percentage: Decimal
    reason: Optional[str] = None

    @field_validator("percentage", mode="before")
    @classmethod
    def check_percentage(cls, v: object) -> Decimal:
        return validate_adjustment_percentage(v)

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_reason(v)


class AdjustmentPreviewRow(BaseModel):
    route_id: int
    route_name: str
    scope_label: str = "General"
    cooperativa_id: Optional[int] = None
    cooperativa_name: Optional[str] = None
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None
    current_price: Decimal
    calculated_price: Decimal
    new_price: Decimal
    status: Literal["CAMBIA", "SIN_CAMBIO", "FUERA_DE_RANGO"]
    error_message: Optional[str] = None


class OmittedRouteInfo(BaseModel):
    route_id: int
    route_name: str
    omission_reason: Literal["SIN_PRECIO", "INACTIVA", "COOPERATIVA_INACTIVA"]
    cooperativa_name: Optional[str] = None


class AdjustmentPreviewResponse(BaseModel):
    percentage: Decimal
    operation_id: str
    version: str
    rows: List[AdjustmentPreviewRow]
    omitted_routes: List[OmittedRouteInfo]
    omitted_without_price_count: int
    omitted_inactive_count: int
    omitted_inactive_cooperativa_count: int = 0
    changed_count: int
    unchanged_count: int
    out_of_range_count: int
    can_confirm: bool


class AdjustmentConfirmRequest(BaseModel):
    percentage: Decimal
    operation_id: str
    version: str
    reason: Optional[str] = None

    @field_validator("percentage", mode="before")
    @classmethod
    def check_percentage(cls, v: object) -> Decimal:
        return validate_adjustment_percentage(v)

    @field_validator("operation_id", "version")
    @classmethod
    def check_non_empty_tokens(cls, v: str) -> str:
        cleaned = v.strip() if v else ""
        if not cleaned or len(cleaned) > 128:
            raise ValueError("Identificador o versión de vista previa inválido")
        return cleaned

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_reason(v)


class AdjustmentConfirmResponse(BaseModel):
    operation_id: str
    percentage: Decimal
    applied_count: int
    unchanged_count: int
    message: str


class LastReversibleOperationResponse(BaseModel):
    has_reversible: bool
    operation_id: Optional[str] = None
    percentage: Optional[Decimal] = None
    affected_routes: Optional[int] = None
    reason: Optional[str] = None
    created_by_name: Optional[str] = None
    created_at: Optional[datetime] = None


class RollbackPreviewRow(BaseModel):
    route_id: int
    route_name: str
    scope_label: str = "General"
    cooperativa_id: Optional[int] = None
    cooperativa_name: Optional[str] = None
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None
    current_price: Optional[Decimal] = None
    adjusted_price: Decimal
    restored_price: Decimal
    status: Literal[
        "RESTAURA",
        "OMITIDA_MODIFICADA",
        "OMITIDA_INACTIVA",
        "OMITIDA_COOPERATIVA_INACTIVA",
    ]
    omission_message: Optional[str] = None


class RollbackPreviewResponse(BaseModel):
    target_operation_id: str
    revert_operation_id: str
    version: str
    original_percentage: Decimal
    original_created_at: datetime
    original_reason: Optional[str] = None
    rows: List[RollbackPreviewRow]
    restorable_count: int
    omitted_modified_count: int
    omitted_inactive_count: int
    can_confirm: bool


class RollbackConfirmRequest(BaseModel):
    target_operation_id: str
    revert_operation_id: str
    version: str
    reason: Optional[str] = None

    @field_validator("target_operation_id", "revert_operation_id", "version")
    @classmethod
    def check_non_empty_tokens(cls, v: str) -> str:
        cleaned = v.strip() if v else ""
        if not cleaned or len(cleaned) > 128:
            raise ValueError("Identificador o versión de vista previa inválido")
        return cleaned

    @field_validator("reason")
    @classmethod
    def check_reason(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_reason(v)


class RollbackConfirmResponse(BaseModel):
    target_operation_id: str
    revert_operation_id: str
    restored_count: int
    omitted_count: int
    message: str


class PriceHistoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    route_id: int
    previous_price: Optional[Decimal] = None
    new_price: Decimal
    change_type: str
    percentage: Optional[Decimal] = None
    reason: Optional[str] = None
    operation_id: Optional[str] = None
    changed_by_user_id: Optional[int] = None
    changed_by_name: Optional[str] = None
    created_at: datetime


class PriceHistoryResponse(BaseModel):
    route_id: int
    route_name: str
    current_price: Optional[Decimal] = None
    items: List[PriceHistoryItemResponse]


class RoutePriceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cooperativa_id: Optional[int] = None
    origin_id: int
    destination_id: int
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None
    name: str
    distance_km: Decimal
    estimated_time_minutes: int
    current_price: Optional[Decimal] = None
    is_active: bool
    adoption_id: Optional[int] = None
    adoption_is_active: Optional[bool] = None
    updated_at: datetime


class CooperativaSpecificPricesGroupResponse(BaseModel):
    cooperativa_id: int
    cooperativa_name: str
    cooperativa_is_active: bool
    routes: List[RoutePriceItemResponse]


class CooperativaPricingContextResponse(BaseModel):
    cooperativa_id: int
    cooperativa_name: str
    cooperativa_is_active: bool


class NationalFareResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    discount_percentage: Decimal
    legal_basis: str
    legal_url: Optional[str] = None
    secondary_legal_url: Optional[str] = None


class TerminalFeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    passenger_group: str
    amount: Decimal
    legal_basis: str
    legal_url: Optional[str] = None
    notes: Optional[str] = None


class TerminalParametersResponse(BaseModel):
    national_fares: List[NationalFareResponse]
    terminal_fees: List[TerminalFeeResponse]


class CooperativaFareCreate(BaseModel):
    name: str
    adjustment_type: str
    percentage: Decimal
    requires_verification: bool = False
    conditions: Optional[str] = None

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return validate_fare_name(v)

    @field_validator("adjustment_type")
    @classmethod
    def check_type(cls, v: str) -> str:
        cleaned = v.strip().upper() if v else ""
        if cleaned not in VALID_FARE_ADJUSTMENT_TYPES:
            raise ValueError(ERROR_FARE_TYPE_INVALID)
        return cleaned

    @field_validator("conditions")
    @classmethod
    def check_conditions(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_conditions(v)

    @model_validator(mode="after")
    def check_percentage_for_type(self) -> "CooperativaFareCreate":
        self.percentage = validate_fare_percentage(self.adjustment_type, self.percentage)
        return self


class CooperativaFareUpdate(CooperativaFareCreate):
    pass


class CooperativaFareStatusUpdate(BaseModel):
    is_active: bool


class CooperativaFareResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cooperativa_id: int
    name: str
    adjustment_type: str
    percentage: Decimal
    signed_percentage: Decimal
    formatted_percentage: str
    requires_verification: bool
    conditions: Optional[str] = None
    is_active: bool
    cleared_frequencies_count: int = 0
    cleared_trips_count: int = 0
    created_at: datetime
    updated_at: datetime
