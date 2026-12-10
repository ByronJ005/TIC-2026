from datetime import datetime
import json
from typing import List, Optional

from src.core.datetime_utils import as_utc, ecuador_local_date, utc_now
from src.core.trips import (
    TripSeatStatus,
    compute_effective_status,
    compute_sales_windows,
)
from src.models.trip import Trip
from src.schemas.trip_schemas import TripResponse
from src.services.trip_guard import TripReservationGuard


def serialize_trip_snapshot(trip: Trip, now: Optional[datetime] = None) -> str:
    ref_now = now or utc_now()
    return json.dumps(
        {
            "id": trip.id,
            "route_id": trip.route_id,
            "frequency_id": trip.frequency_id,
            "origin_trip_id": trip.origin_trip_id,
            "paired_trip_id": trip.paired_trip_id,
            "bus_id": trip.bus_id,
            "original_bus_id": trip.original_bus_id,
            "departure_at": trip.departure_at.isoformat() if trip.departure_at else None,
            "scheduled_at": trip.scheduled_at.isoformat() if trip.scheduled_at else None,
            "estimated_arrival_at": (
                trip.estimated_arrival_at.isoformat()
                if trip.estimated_arrival_at
                else None
            ),
            "trip_type": trip.trip_type,
            "stored_status": trip.status,
            "effective_status": compute_effective_status(trip, ref_now),
            "service_category": trip.service_category,
            "surcharge_fare_id": trip.surcharge_fare_id,
            "reason": trip.reason,
            "affected_cause": trip.affected_cause,
            "cancel_reason": trip.cancel_reason,
        },
        ensure_ascii=False,
    )


def to_trip_response(
    trip: Trip,
    *,
    now: Optional[datetime] = None,
    trip_guard: Optional[TripReservationGuard] = None,
    continuity_warnings: Optional[List[str]] = None,
) -> TripResponse:
    ref_now = now or utc_now()
    eff_status = compute_effective_status(trip, ref_now)

    seats = list(trip.seats or [])
    total_seats = len(seats)
    available_seats = sum(
        1 for s in seats if s.status == TripSeatStatus.DISPONIBLE.value
    )
    blocked_seats = sum(
        1 for s in seats if s.status == TripSeatStatus.BLOQUEADO.value
    )
    reserved_seats = sum(
        1 for s in seats if s.status == TripSeatStatus.RESERVADO.value
    )
    sold_seats = sum(1 for s in seats if s.status == TripSeatStatus.VENDIDO.value)

    windows = compute_sales_windows(
        effective_status=eff_status,
        has_bus=(trip.bus_id is not None),
        departure_at=trip.departure_at,
        available_seats=available_seats,
        now=ref_now,
    )

    active_res_count = 0
    if trip_guard is not None:
        count_fn = getattr(trip_guard, "count_trip_active_reservations", None)
        if callable(count_fn):
            active_res_count = int(count_fn(trip.id))

    route = trip.route
    bus = trip.bus
    orig_bus = trip.original_bus
    fare = trip.surcharge_fare

    return TripResponse(
        id=trip.id,
        cooperativa_id=trip.cooperativa_id,
        route_id=trip.route_id,
        route_name=route.name if route else None,
        origin_id=route.origin_id if route else None,
        destination_id=route.destination_id if route else None,
        origin_name=route.origin.name if route and route.origin else None,
        destination_name=route.destination.name if route and route.destination else None,
        frequency_id=trip.frequency_id,
        origin_trip_id=trip.origin_trip_id,
        paired_trip_id=trip.paired_trip_id,
        bus_id=trip.bus_id,
        bus_number=bus.bus_number if bus else None,
        bus_plate=bus.plate if bus else None,
        bus_seat_count=bus.seat_count if bus else None,
        original_bus_id=trip.original_bus_id,
        original_bus_number=orig_bus.bus_number if orig_bus else None,
        original_bus_plate=orig_bus.plate if orig_bus else None,
        original_bus_seat_count=orig_bus.seat_count if orig_bus else None,
        departure_at=as_utc(trip.departure_at),  # type: ignore[arg-type]
        scheduled_at=as_utc(trip.scheduled_at),  # type: ignore[arg-type]
        estimated_arrival_at=as_utc(trip.estimated_arrival_at),  # type: ignore[arg-type]
        local_date=ecuador_local_date(trip.departure_at),
        trip_type=trip.trip_type,
        status=eff_status,
        stored_status=trip.status,
        effective_status=eff_status,
        service_category=trip.service_category,
        surcharge_fare_id=trip.surcharge_fare_id,
        surcharge_fare_name=fare.name if fare else None,
        surcharge_percentage=fare.percentage if fare else None,
        route_current_price=route.current_price if route else None,
        reason=trip.reason,
        affected_cause=trip.affected_cause,
        cancel_reason=trip.cancel_reason,
        generation_batch_id=trip.generation_batch_id,
        active_reservations_count=active_res_count,
        total_seats=total_seats,
        available_seats=available_seats,
        blocked_seats=blocked_seats,
        reserved_seats=reserved_seats,
        sold_seats=sold_seats,
        online_sales_closes_at=windows.online_sales_closes_at,
        payment_closes_at=windows.payment_closes_at,
        direct_sale_only_from_at=windows.direct_sale_only_from_at,
        can_sell_online=windows.can_sell_online,
        can_sell_at_counter=windows.can_sell_at_counter,
        can_reserve_unpaid_at_counter=windows.can_reserve_unpaid_at_counter,
        direct_sale_only_at_counter=windows.direct_sale_only_at_counter,
        continuity_warnings=list(continuity_warnings or []),
        created_at=as_utc(trip.created_at),  # type: ignore[arg-type]
        updated_at=as_utc(trip.updated_at),  # type: ignore[arg-type]
    )
