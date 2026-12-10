from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_REPOSO, BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import ServiceCategory, TripStatus, TripType
from src.models import (
    Bus,
    BusSeat,
    BusType,
    Cooperativa,
    Locality,
    Route,
    Trip,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.trip_schemas import (
    TripBusAssignManualRequest,
    TripBusReplaceRequest,
    TripPairLinkRequest,
)
from src.services.trip_assignment_service import TripAssignmentService
from tests.test_trip_service import FakeTripReservationsGuard


def _make_bus(db, coop_id: int, num: int, plate: str, seats: int, status: str) -> Bus:
    bus_type = BusType.DOBLE_PISO.value if seats > 45 else BusType.ESTANDAR.value
    first_floor = 12 if seats > 45 else None
    b = Bus(
        cooperativa_id=coop_id,
        bus_number=num,
        plate=plate,
        bus_type=bus_type,
        seat_count=seats,
        first_floor_seat_count=first_floor,
        status=status,
    )
    db.add(b)
    db.flush()
    db.add_all(
        [
            BusSeat(
                bus_id=b.id,
                seat_number=i,
                floor=(1 if first_floor is None or i <= first_floor else 2),
                is_active=True,
            )
            for i in range(1, seats + 1)
        ]
    )
    db.flush()
    return b


def test_pair_atomic_replace_capacity_suggest_cancel_and_unassign(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop, l1, l2])
    db_session.flush()

    admin = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="A",
        email="admin@loja.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop.id,
        is_active=True,
    )
    admin.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    UserRepository(db_session).create(admin)

    r_ida = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=120,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r_ret = Route(
        cooperativa_id=coop.id,
        origin_id=l2.id,
        destination_id=l1.id,
        name="Cuenca - Loja",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=120,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add_all([r_ida, r_ret])
    db_session.flush()

    bus_42_init = _make_bus(db_session, coop.id, 1, "LAA-1001", 42, BUS_STATUS_EN_SERVICIO)
    bus_40_small = _make_bus(db_session, coop.id, 2, "LAA-1002", 40, BUS_STATUS_EN_REPOSO)
    bus_44_big = _make_bus(db_session, coop.id, 3, "LAA-1003", 44, BUS_STATUS_EN_REPOSO)

    dep_ida = combine_local(date(2026, 12, 10), time(8, 0))
    dep_ret = combine_local(date(2026, 12, 10), time(12, 0))

    t_ida = Trip(
        cooperativa_id=coop.id,
        route_id=r_ida.id,
        departure_at=dep_ida,
        scheduled_at=dep_ida,
        estimated_arrival_at=compute_estimated_arrival(dep_ida, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_ret = Trip(
        cooperativa_id=coop.id,
        route_id=r_ret.id,
        departure_at=dep_ret,
        scheduled_at=dep_ret,
        estimated_arrival_at=compute_estimated_arrival(dep_ret, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([t_ida, t_ret])
    db_session.commit()

    fixed_now = combine_local(date(2026, 12, 10), time(6, 0))
    svc = TripAssignmentService(db_session, now_provider=lambda: fixed_now)

    # Link pair and assign bus_42_init -> both get bus_42_init!
    svc.link_trip_pair(t_ida.id, TripPairLinkRequest(return_trip_id=t_ret.id), admin)
    svc.assign_manual(t_ida.id, TripBusAssignManualRequest(bus_id=bus_42_init.id), admin)
    db_session.refresh(t_ret)
    assert t_ret.bus_id == bus_42_init.id
    assert t_ret.status == TripStatus.PROGRAMADO.value

    # CA-155: Eligible replacement list offers bus_44_big (>= 42) and excludes bus_40_small (< 42)
    elig = svc.list_eligible_buses(t_ida.id, admin, for_replacement=True)
    candidate_ids = {c.bus_id for c in elig.items}
    assert bus_44_big.id in candidate_ids
    assert bus_40_small.id not in candidate_ids
    assert elig.suggest_cancel is False

    # Attempt replacing with smaller bus_40_small rejected
    with pytest.raises(HTTPException) as small_exc:
        svc.replace_bus(t_ida.id, TripBusReplaceRequest(bus_id=bus_40_small.id), admin)
    assert small_exc.value.status_code == 422

    # Atomic replacement with bus_44_big updates BOTH trips of the pair!
    svc.replace_bus(t_ida.id, TripBusReplaceRequest(bus_id=bus_44_big.id), admin)
    db_session.refresh(t_ida)
    db_session.refresh(t_ret)
    assert t_ida.bus_id == bus_44_big.id
    assert t_ret.bus_id == bus_44_big.id
    assert len(t_ida.seats) == 44

    # If no bus >= 44 exists, suggest_cancel == True
    elig_after = svc.list_eligible_buses(t_ida.id, admin, for_replacement=True)
    assert elig_after.items == []
    assert elig_after.suggest_cancel is True

    # Unassign blocked if trip has reservations
    svc_with_res = TripAssignmentService(
        db_session,
        trip_guard=FakeTripReservationsGuard({t_ida.id: [99]}),
        now_provider=lambda: fixed_now,
    )
    with pytest.raises(HTTPException) as unassign_res_exc:
        svc_with_res.unassign_bus(t_ida.id, admin)
    assert unassign_res_exc.value.status_code == 422

    # Unassign without reservations clears inventory and sets both paired trips back to PENDIENTE_BUS
    unassigned = svc.unassign_bus(t_ida.id, admin)
    assert unassigned.effective_status == TripStatus.PENDIENTE_BUS.value
    assert unassigned.total_seats == 0
    db_session.refresh(t_ret)
    assert t_ret.status == TripStatus.PENDIENTE_BUS.value
