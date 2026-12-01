from dataclasses import dataclass
from typing import List, Optional, Protocol, Sequence

from src.core.buses import (
    ERROR_MIN_ACTIVE_SEATS,
    MIN_ACTIVE_SEATS,
    compute_seat_floor,
    validate_seat_structure,
)


class SeatLike(Protocol):
    seat_number: int
    floor: int
    is_active: bool


@dataclass(frozen=True)
class SeatFloorUpdate:
    seat_number: int
    old_floor: int
    new_floor: int
    is_active: bool


@dataclass(frozen=True)
class SeatCreateSpec:
    seat_number: int
    floor: int
    is_active: bool = True


@dataclass(frozen=True)
class SeatRemovedSnapshot:
    seat_number: int
    floor: int
    is_active: bool


@dataclass(frozen=True)
class SeatSyncPlan:
    floor_updates: List[SeatFloorUpdate]
    to_create: List[SeatCreateSpec]
    to_remove: List[SeatRemovedSnapshot]
    projected_total_seats: int
    projected_active_seats: int


def plan_seat_sync(
    existing_seats: Sequence[SeatLike],
    bus_type: str,
    target_seat_count: int,
    first_floor_seat_count: Optional[int] = None,
) -> SeatSyncPlan:
    """
    Computes an atomic synchronization plan from existing seats to the new
    bus structure (type, total capacity, and first-floor distribution):
    - Seats 1..min(N, M) preserve their is_active state and only update floor if changed.
    - Seats N+1..M (when M > N) are created active with their calculated floor.
    - Seats M+1..N (when M < N) are removed from the end, capturing a snapshot for audit.
    - Rejects the plan if projected active seats drop below MIN_ACTIVE_SEATS (10).
    """
    validated_total, validated_first_floor = validate_seat_structure(
        bus_type,
        target_seat_count,
        first_floor_seat_count,
    )

    ordered_existing = sorted(existing_seats, key=lambda s: s.seat_number)
    current_count = len(ordered_existing)
    kept_limit = min(current_count, validated_total)

    floor_updates: List[SeatFloorUpdate] = []
    kept_active_count = 0

    for seat in ordered_existing:
        if seat.seat_number <= kept_limit:
            is_seat_active = bool(seat.is_active)
            if is_seat_active:
                kept_active_count += 1
            new_floor = compute_seat_floor(
                seat.seat_number,
                bus_type,
                validated_first_floor,
            )
            if seat.floor != new_floor:
                floor_updates.append(
                    SeatFloorUpdate(
                        seat_number=seat.seat_number,
                        old_floor=seat.floor,
                        new_floor=new_floor,
                        is_active=is_seat_active,
                    )
                )

    to_create: List[SeatCreateSpec] = []
    if validated_total > current_count:
        for seat_num in range(current_count + 1, validated_total + 1):
            to_create.append(
                SeatCreateSpec(
                    seat_number=seat_num,
                    floor=compute_seat_floor(
                        seat_num,
                        bus_type,
                        validated_first_floor,
                    ),
                    is_active=True,
                )
            )

    to_remove: List[SeatRemovedSnapshot] = [
        SeatRemovedSnapshot(
            seat_number=seat.seat_number,
            floor=seat.floor,
            is_active=bool(seat.is_active),
        )
        for seat in ordered_existing
        if seat.seat_number > validated_total
    ]

    projected_active = kept_active_count + len(to_create)
    if projected_active < MIN_ACTIVE_SEATS:
        raise ValueError(ERROR_MIN_ACTIVE_SEATS)

    return SeatSyncPlan(
        floor_updates=floor_updates,
        to_create=to_create,
        to_remove=to_remove,
        projected_total_seats=validated_total,
        projected_active_seats=projected_active,
    )
