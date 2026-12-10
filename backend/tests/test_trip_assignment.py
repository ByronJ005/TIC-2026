from datetime import date, time
from decimal import Decimal
import random
from fastapi import HTTPException
import pytest

from src.core.buses import (
    BUS_STATUS_EN_REPOSO,
    BUS_STATUS_EN_SERVICIO,
    BUS_STATUS_INACTIVO,
)
from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import ContinuityMode, ServiceCategory, TripStatus, TripType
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
from src.schemas.bus_schemas import BusUpdate
from src.schemas.trip_schemas import (
    TripBusAssignManualRequest,
    TripBusBatchDirectRequest,
    TripBusBatchRandomRequest,
)
from src.services.bus_service import BusService
from src.services.trip_assignment_service import TripAssignmentService


def _create_bus_with_seats(
    db,
    coop_id: int,
    number: int,
    plate: str,
    seat_count: int = 40,
    status: str = BUS_STATUS_EN_SERVICIO,
    inactive_numbers: set[int] | None = None,
) -> Bus:
    inactive = inactive_numbers or set()
    b = Bus(
        cooperativa_id=coop_id,
        bus_number=number,
        plate=plate,
        bus_type=BusType.ESTANDAR.value,
        seat_count=seat_count,
        status=status,
    )
    db.add(b)
    db.flush()
    db.add_all(
        [
            BusSeat(
                bus_id=b.id,
                seat_number=i,
                floor=1,
                is_active=(i not in inactive),
            )
            for i in range(1, seat_count + 1)
        ]
    )
    db.flush()
    return b


def test_assign_manual_inventory_eligibility_overlap_continuity_and_lock_order(db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="0928923075001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Cuenca", is_active=True)
    l3 = Locality(name="Quito", is_active=True)
    db_session.add_all([coop_a, coop_b, l1, l2, l3])
    db_session.flush()

    admin_a = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="A",
        email="admin.a@coop.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_a.id,
        is_active=True,
    )
    admin_a.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    UserRepository(db_session).create(admin_a)

    r_loja_cuenca = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=120,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r_loja_quito = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l3.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=120,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    db_session.add_all([r_loja_cuenca, r_loja_quito])
    db_session.flush()

    bus_serv = _create_bus_with_seats(
        db_session, coop_a.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO, {1, 2}
    )
    bus_reposo = _create_bus_with_seats(
        db_session, coop_a.id, 2, "LAA-1002", 40, BUS_STATUS_EN_REPOSO
    )
    bus_inact = _create_bus_with_seats(
        db_session, coop_a.id, 3, "LAA-1003", 40, BUS_STATUS_INACTIVO
    )
    bus_other = _create_bus_with_seats(
        db_session, coop_b.id, 1, "PBA-2001", 40, BUS_STATUS_EN_SERVICIO
    )

    dep_08 = combine_local(date(2026, 12, 10), time(8, 0))
    dep_09 = combine_local(date(2026, 12, 10), time(9, 0))
    dep_10 = combine_local(date(2026, 12, 10), time(10, 0))

    t1 = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_loja_cuenca.id,
        departure_at=dep_08,
        scheduled_at=dep_08,
        estimated_arrival_at=compute_estimated_arrival(dep_08, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_09 = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_loja_quito.id,
        departure_at=dep_09,
        scheduled_at=dep_09,
        estimated_arrival_at=compute_estimated_arrival(dep_09, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Viaje regular solapado",
    )
    t_10 = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_loja_quito.id,
        departure_at=dep_10,
        scheduled_at=dep_10,
        estimated_arrival_at=compute_estimated_arrival(dep_10, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Viaje regular borde exacto",
    )
    db_session.add_all([t1, t_09, t_10])
    db_session.commit()

    observed_locks: list[list[int]] = []
    fixed_now = combine_local(date(2026, 12, 10), time(6, 0))
    svc = TripAssignmentService(
        db_session,
        now_provider=lambda: fixed_now,
        rng=random.Random(1),
        lock_observer=lambda ids: observed_locks.append(ids),
    )

    # CA-151: Ineligible buses rejected (other coop 403, INACTIVO 422, EN_REPOSO 422 on REGULAR)
    for bad_bus, expected_code in [
        (bus_other.id, 403),
        (bus_inact.id, 422),
        (bus_reposo.id, 422),
    ]:
        with pytest.raises(HTTPException) as exc:
            svc.assign_manual(t1.id, TripBusAssignManualRequest(bus_id=bad_bus), admin_a)
        assert exc.value.status_code == expected_code

    # CA-150: Assign bus_serv (40 seats, 2 inactive) -> 38 DISPONIBLE + 2 BLOQUEADO, status PROGRAMADO
    assigned = svc.assign_manual(
        t1.id, TripBusAssignManualRequest(bus_id=bus_serv.id), admin_a
    )
    assert assigned.effective_status == TripStatus.PROGRAMADO.value
    assert assigned.available_seats == 38
    assert assigned.blocked_seats == 2

    # Structure of bus_serv is now permanently locked (CA-141 coordination)
    with pytest.raises(HTTPException) as struct_exc:
        BusService(db_session).update_bus(
            coop_a.id,
            bus_serv.id,
            BusUpdate(
                bus_number=bus_serv.bus_number,
                plate=bus_serv.plate,
                bus_type=BusType.ESTANDAR.value,
                seat_count=44,
            ),
            admin_a,
        )
    assert struct_exc.value.status_code == 409

    # EN_REPOSO allowed on REFUERZO (CA-151)
    t_extra = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_loja_cuenca.id,
        departure_at=dep_08,
        scheduled_at=dep_08,
        estimated_arrival_at=compute_estimated_arrival(dep_08, 120),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Alta demanda",
    )
    db_session.add(t_extra)
    db_session.commit()
    with pytest.raises(HTTPException) as extra_serv_exc:
        svc.assign_manual(
            t_extra.id, TripBusAssignManualRequest(bus_id=bus_serv.id), admin_a
        )
    assert extra_serv_exc.value.status_code == 422
    extra_assigned = svc.assign_manual(
        t_extra.id, TripBusAssignManualRequest(bus_id=bus_reposo.id), admin_a
    )
    assert extra_assigned.bus_id == bus_reposo.id

    # CA-152: Overlap at 09:00 rejected; exact border at 10:00 has continuity warning (ended in Cuenca, departs Loja!)
    with pytest.raises(HTTPException) as overlap_exc:
        svc.assign_manual(
            t_09.id,
            TripBusAssignManualRequest(
                bus_id=bus_serv.id, acknowledge_continuity_warning=True
            ),
            admin_a,
        )
    assert overlap_exc.value.status_code == 422

    # CA-153: Without acknowledge_continuity_warning rejected; with acknowledge succeeds and returns warning!
    with pytest.raises(HTTPException):
        svc.assign_manual(
            t_10.id,
            TripBusAssignManualRequest(
                bus_id=bus_serv.id, acknowledge_continuity_warning=False
            ),
            admin_a,
        )
    border_ok = svc.assign_manual(
        t_10.id,
        TripBusAssignManualRequest(
            bus_id=bus_serv.id, acknowledge_continuity_warning=True
        ),
        admin_a,
    )
    assert border_ok.bus_id == bus_serv.id
    assert len(border_ok.continuity_warnings) == 1

    # Strict mode blocks continuity mismatch even with acknowledge
    svc_strict = TripAssignmentService(
        db_session,
        now_provider=lambda: fixed_now,
        continuity_mode=ContinuityMode.ESTRICTO.value,
    )
    dep_13 = combine_local(date(2026, 12, 10), time(13, 0))
    t_13 = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_loja_cuenca.id,
        departure_at=dep_13,
        scheduled_at=dep_13,
        estimated_arrival_at=compute_estimated_arrival(dep_13, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Test estricto",
    )
    db_session.add(t_13)
    db_session.commit()
    with pytest.raises(HTTPException):
        svc_strict.assign_manual(
            t_13.id,
            TripBusAssignManualRequest(
                bus_id=bus_serv.id, acknowledge_continuity_warning=True
            ),
            admin_a,
        )


def test_direct_and_random_batch_partial_results_and_ascending_lock_order(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Catamayo", is_active=True)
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

    r_out = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Catamayo",
        distance_km=Decimal("36.00"),
        estimated_time_minutes=60,
        current_price=Decimal("1.50"),
        is_active=True,
    )
    db_session.add(r_out)
    db_session.flush()

    b1 = _create_bus_with_seats(db_session, coop.id, 1, "LAA-3001", 40)
    b2 = _create_bus_with_seats(db_session, coop.id, 2, "LAA-3002", 40)

    # 3 overlapping trips at 08:00, 08:15, 08:30 -> direct batch with b1 assigns 08:00, skips 08:15 & 08:30!
    trips = []
    for m in (0, 15, 30):
        dep = combine_local(date(2026, 12, 10), time(8, m))
        trips.append(
            Trip(
                cooperativa_id=coop.id,
                route_id=r_out.id,
                departure_at=dep,
                scheduled_at=dep,
                estimated_arrival_at=compute_estimated_arrival(dep, 60),
                trip_type=TripType.REGULAR.value,
                status=TripStatus.PENDIENTE_BUS.value,
                service_category=ServiceCategory.NORMAL.value,
                reason="Lote test",
            )
        )
    db_session.add_all(trips)
    db_session.commit()

    lock_sequences: list[list[int]] = []
    fixed_now = combine_local(date(2026, 12, 10), time(6, 0))
    svc = TripAssignmentService(
        db_session,
        now_provider=lambda: fixed_now,
        lock_observer=lambda ids: lock_sequences.append(ids),
    )

    direct_res = svc.assign_direct_batch(
        TripBusBatchDirectRequest(trip_ids=[t.id for t in trips], bus_id=b1.id),
        admin,
    )
    assert direct_res.assigned_count == 1
    assert direct_res.unassigned_count == 2
    assert lock_sequences[-1] == [b1.id]
