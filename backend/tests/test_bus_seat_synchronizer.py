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
        first_floor_seat_count=18,
    )
    assert len(plan.to_create) == 50
    floor_1 = [s for s in plan.to_create if s.floor == 1]
    floor_2 = [s for s in plan.to_create if s.floor == 2]
    assert [s.seat_number for s in floor_1] == list(range(1, 19))
    assert [s.seat_number for s in floor_2] == list(range(19, 51))


def test_floor_distribution_change_preserves_is_active_states():
    existing = [
        DummySeat(
            seat_number=i,
            floor=1 if i <= 20 else 2,
            is_active=(i != 22),
        )
        for i in range(1, 51)
    ]
    plan = plan_seat_sync(
        existing,
        BUS_TYPE_DOBLE_PISO,
        target_seat_count=50,
        first_floor_seat_count=25,
    )
    assert plan.to_create == []
    assert plan.to_remove == []
    assert [u.seat_number for u in plan.floor_updates] == [21, 22, 23, 24, 25]
    seat_22_update = next(u for u in plan.floor_updates if u.seat_number == 22)
    assert seat_22_update.old_floor == 2
    assert seat_22_update.new_floor == 1
    assert seat_22_update.is_active is False
    assert plan.projected_active_seats == 49


def test_increase_capacity_adds_active_seats_preserving_existing():
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i > 2))
        for i in range(1, 36)
    ]
    plan = plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=40)
    assert [s.seat_number for s in plan.to_create] == [36, 37, 38, 39, 40]
    assert all(s.is_active and s.floor == 1 for s in plan.to_create)
    assert plan.to_remove == []
    assert plan.projected_active_seats == 38


def test_reduce_capacity_removes_tail_and_captures_audit_snapshot():
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i != 35))
        for i in range(1, 36)
    ]
    plan = plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=32)
    assert plan.to_create == []
    assert [(r.seat_number, r.is_active) for r in plan.to_remove] == [
        (33, True),
        (34, True),
        (35, False),
    ]
    assert plan.projected_active_seats == 32


def test_reduce_capacity_rejected_when_active_seats_fall_below_10():
    # Seats 1..22 inactive, seats 23..35 active (13 active total).
    # Reducing to 30 removes 31..35 (5 active), leaving only 8 active (< 10).
    existing = [
        DummySeat(seat_number=i, floor=1, is_active=(i >= 23))
        for i in range(1, 36)
    ]
    with pytest.raises(ValueError, match="mínimo de 10 asientos activos"):
        plan_seat_sync(existing, BUS_TYPE_ESTANDAR, target_seat_count=30)
