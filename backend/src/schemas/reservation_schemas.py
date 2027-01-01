from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.core.reservations import (
    ERROR_HOLDER_COUNT_INVALID,
    ERROR_HOLDER_EMAIL_REQUIRED,
    ERROR_HOLDER_PHONE_REQUIRED,
    FareSource,
    ensure_unique_documents_in_reservation,
    validate_seat_selection_count,
)
from src.models.user import DocumentType
from src.schemas.validators import (
    ERROR_INVALID_DOCUMENT,
    ERROR_INVALID_EMAIL,
    ERROR_INVALID_NAME,
    get_phone_error,
    is_blank,
    normalize_email,
    validate_ecuadorian_cedula,
    validate_email_format,
    validate_name_format,
    validate_passport,
)


class TripFareOptionResponse(BaseModel):
    fare_source: str
    fare_id: Optional[int] = None
    name: str
    discount_percentage: Decimal
    final_price: Optional[Decimal] = None
    requires_verification: bool
    conditions: Optional[str] = None
    legal_basis: Optional[str] = None


class PublicTripFaresResponse(BaseModel):
    trip_id: int
    cooperativa_id: int
    effective_price: Optional[Decimal] = None
    terminal_fee_notice: str
    documentation_notice: str
    options: List[TripFareOptionResponse]


class ReservationPassengerCreate(BaseModel):
    seat_number: int = Field(..., ge=1, le=64)
    is_holder: bool = False
    first_name: str
    last_name: str
    document_type: DocumentType = DocumentType.CEDULA
    document_number: str
    fare_source: FareSource = FareSource.REGULAR
    fare_id: Optional[int] = None

    @field_validator("first_name", "last_name")
    @classmethod
    def check_name(cls, value: str) -> str:
        trimmed = (value or "").strip()
        if not validate_name_format(trimmed):
            raise ValueError(ERROR_INVALID_NAME)
        return trimmed

    @model_validator(mode="after")
    def validate_document_and_fare(self) -> "ReservationPassengerCreate":
        cleaned_doc = (self.document_number or "").strip()
        if self.document_type == DocumentType.CEDULA:
            if not validate_ecuadorian_cedula(cleaned_doc):
                raise ValueError(ERROR_INVALID_DOCUMENT)
            self.document_number = cleaned_doc
        else:
            if not validate_passport(cleaned_doc):
                raise ValueError(ERROR_INVALID_DOCUMENT)
            self.document_number = cleaned_doc.upper()

        if self.fare_source == FareSource.REGULAR:
            self.fare_id = None
        elif self.fare_id is None or self.fare_id < 1:
            raise ValueError("Debe especificar una tarifa válida para el tipo seleccionado")
        return self


class ReservationCreate(BaseModel):
    trip_id: int = Field(..., ge=1)
    holder_email: str
    holder_phone: str
    passengers: List[ReservationPassengerCreate]

    @field_validator("holder_email")
    @classmethod
    def check_holder_email(cls, value: str) -> str:
        if is_blank(value):
            raise ValueError(ERROR_HOLDER_EMAIL_REQUIRED)
        normalized = normalize_email(value)
        if not validate_email_format(normalized):
            raise ValueError(ERROR_INVALID_EMAIL)
        return normalized

    @field_validator("holder_phone")
    @classmethod
    def check_holder_phone(cls, value: str) -> str:
        if is_blank(value):
            raise ValueError(ERROR_HOLDER_PHONE_REQUIRED)
        cleaned = value.strip()
        phone_error = get_phone_error(cleaned)
        if phone_error:
            raise ValueError(phone_error)
        return cleaned

    @model_validator(mode="after")
    def validate_passengers_collection(self) -> "ReservationCreate":
        validate_seat_selection_count([p.seat_number for p in self.passengers])

        holder_count = sum(1 for p in self.passengers if p.is_holder)
        if holder_count != 1:
            raise ValueError(ERROR_HOLDER_COUNT_INVALID)

        ensure_unique_documents_in_reservation(
            [(p.document_type.value, p.document_number) for p in self.passengers]
        )
        return self


class ReservationPassengerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    seat_number: int
    is_holder: bool
    first_name: str
    last_name: str
    document_type: str
    document_number: str
    fare_source: str
    fare_name: str
    discount_percentage: Decimal
    requires_verification: bool
    fare_conditions: Optional[str] = None
    base_price: Decimal
    final_price: Decimal


class ReservationResponse(BaseModel):
    id: int
    code: str
    trip_id: int
    cooperativa_id: int
    cooperativa_name: str
    route_name: str
    origin_name: str
    destination_name: str
    departure_at: datetime
    estimated_arrival_at: datetime
    local_date: date
    bus_number: int
    bus_type: str
    service_category: str
    status: str
    holder_email: str
    holder_phone: str
    seat_count: int
    total_amount: Decimal
    payment_closes_at: datetime
    expired_at: Optional[datetime] = None
    created_at: datetime
    requires_documentation_notice: bool
    terminal_fee_notice: str
    passengers: List[ReservationPassengerResponse]


class ReservationListResponse(BaseModel):
    items: List[ReservationResponse]
    total: int
