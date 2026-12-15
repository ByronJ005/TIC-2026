from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class PublicCooperativeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: Optional[str] = None
    phone: Optional[str] = None
    logo_url: Optional[str] = None


class PublicCooperativeListResponse(BaseModel):
    items: List[PublicCooperativeItem]
    total: int


class PublicFrequencyItem(BaseModel):
    id: int
    cooperativa_id: int
    route_id: int
    route_name: str
    origin_id: int
    origin_name: str
    destination_id: int
    destination_name: str
    mode: str
    departure_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    interval_minutes: Optional[int] = None
    weekdays: List[int]
    valid_from: date
    valid_until: Optional[date] = None
    service_category: str


class PublicFrequencyListResponse(BaseModel):
    cooperativa: PublicCooperativeItem
    items: List[PublicFrequencyItem]
    total: int


class PublicLocalityItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PublicLocalityListResponse(BaseModel):
    items: List[PublicLocalityItem]
    total: int


class PublicRouteStopItem(BaseModel):
    id: int
    locality_id: int
    locality_name: str
    stop_order: int


class PublicTripItem(BaseModel):
    id: int
    cooperativa_id: int
    cooperativa_name: str
    cooperativa_logo_url: Optional[str] = None
    route_id: int
    route_name: str
    origin_id: int
    origin_name: str
    destination_id: int
    destination_name: str
    distance_km: Decimal
    estimated_time_minutes: int
    departure_at: datetime
    estimated_arrival_at: datetime
    local_date: date
    bus_number: int
    bus_type: str
    bus_brand: Optional[str] = None
    service_category: str
    base_price: Optional[Decimal] = None
    surcharge_percentage: Optional[Decimal] = None
    effective_price: Optional[Decimal] = None
    total_seats: int
    available_seats: int
    is_sold_out: bool


class PublicTripListResponse(BaseModel):
    items: List[PublicTripItem]
    total: int


class PublicTripDetailResponse(PublicTripItem):
    stops: List[PublicRouteStopItem]


class PublicTripSeatItem(BaseModel):
    seat_number: int
    floor: int
    status: str


class PublicTripSeatMapResponse(BaseModel):
    trip_id: int
    bus_type: str
    first_floor_seat_count: Optional[int] = None
    total_seats: int
    available_seats: int
    unavailable_seats: int
    reserved_seats: int
    sold_seats: int
    seats: List[PublicTripSeatItem]
