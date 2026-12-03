from dataclasses import dataclass
import pytest

from src.core.buses import BUS_TYPE_DOBLE_PISO, BUS_TYPE_ESTANDAR
from src.services.bus_seat_synchronizer import plan_seat_sync


@dataclass
class DummySeat:
    seat_number: int
    floor: int
    is_active: bool = True


def test_initial_generation_estandar():
    plan = plan_seat_sync([], BUS_TYPE_ESTANDAR, target_seat_count=40)
    assert len(plan.to_create) == 40
    assert plan.floor_updates == []
    assert plan.to_remove == []
    assert all(s.floor == 1 and s.is_active for s in plan.to_create)
    assert plan.projected_active_seats == 40


def test_initial_generation_doble_piso():
    plan = plan_seat_sync(
        [],
        BUS_TYPE_DOBLE_PISO,
        target_seat_count=50,
        first_floor_seat_count=16,
    )
    assert len(plan.to_create) == 50
    floor_1 = [s for s in plan.to_create if s.floor == 1]
    floor_2 = [s for s in plan.to_create if s.floor == 2]
    assert [s.seat_number for s in floor_1] == list(range(1, 17))
    assert [s.seat_number for s in floor_2] == list(range(17, 51))


def test_floor_distribution_change_preserves_is_active_states():
    existing = [
        DummySeat(
            seat_number=i,
            floor=1 if i <= 12 else 2,
            is_active=(i != 14),
        )
        for i in range(1, 51)
    ]
    plan = plan_seat_sync(
        existing,
        BUS_TYPE_DOBLE_PISO,
        target_seat_count=50,
        first_floor_seat_count=16,
    )
    assert plan.to_create == []
    assert plan.to_remove == []
    assert [u.seat_number for u in plan.floor_updates] == [13, 14, 15, 16]
    seat_14_update = next(u for u in plan.floor_updates if u.seat_number == 14)
    assert seat_14_update.old_floor == 2
    assert seat_14_update.new_floor == 1
    assert seat_14_update.is_active is False
    assert plan.projected_active_seats == 49


def test_increase_capacity_adds_active_seats_preserving_existing():
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i > 2))
        for i in range(1, 41)
    ]
    plan = plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=45)
    assert [s.seat_number for s in plan.to_create] == [41, 42, 43, 44, 45]
    assert all(s.is_active and s.floor == 1 for s in plan.to_create)
    assert plan.to_remove == []
    assert plan.projected_active_seats == 43


def test_reduce_capacity_removes_tail_and_captures_audit_snapshot():
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i != 45))
        for i in range(1, 46)
    ]
    plan = plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=42)
    assert plan.to_create == []
    assert [(r.seat_number, r.is_active) for r in plan.to_remove] == [
        (43, True),
        (44, True),
        (45, False),
    ]
    assert plan.projected_active_seats == 42


def test_reduce_capacity_rejected_when_active_seats_fall_below_10():
    # Seats 1..32 inactive, seats 33..45 active (13 active total).
    # Reducing to 40 removes 41..45 (5 active), leaving only 8 active (< 10).
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i >= 33))
        for i in range(1, 46)
    ]
    with pytest.raises(ValueError, match="mínimo de 10 asientos activos"):
        plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=40)
