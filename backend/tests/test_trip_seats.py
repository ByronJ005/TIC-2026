from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import combine_local, compute_estimated_arrival, utc_now
from src.core.security import hash_password
from src.core.trips import (
    SeatBlockOrigin,
    ServiceCategory,
    TripSeatStatus,
    TripStatus,
    TripType,
)
from src.models import (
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
from src.schemas.bus_schemas import BusSeatStatusUpdate
from src.schemas.trip_schemas import (
    TripBusAssignManualRequest,
    TripSeatBlockRequest,
)
from src.services.bus_service import BusService
from src.services.trip_assignment_service import TripAssignmentService
from src.services.trip_seat_service import TripSeatService
from tests.test_trip_assignment import _create_bus_with_seats


def test_manual_seat_block_min_10_bus_sync_and_in_progress_rejected(db_session):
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

    route = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=180,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add(route)
    db_session.flush()

    # Future trip 2 days from real utc_now so BusService.update_seat_status sees it as future!
    dep_future = compute_estimated_arrival(utc_now(), 60 * 24 * 2)
    bus = _create_bus_with_seats(db_session, coop.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)

    trip = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=dep_future,
        scheduled_at=dep_future,
        estimated_arrival_at=compute_estimated_arrival(dep_future, 180),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(trip)
    db_session.commit()

    TripAssignmentService(db_session).assign_manual(
        trip.id, TripBusAssignManualRequest(bus_id=bus.id), admin
    )
    seat_svc = TripSeatService(db_session)

    # CA-156: Block seat #3 manually, then unblock, then re-block #3 so it remains MANUAL
    blocked_3 = seat_svc.block_seat_manual(
        trip.id, 3, TripSeatBlockRequest(reason="Cinturón averiado"), admin
    )
    assert blocked_3.status == TripSeatStatus.BLOQUEADO.value
    assert blocked_3.block_origin == SeatBlockOrigin.MANUAL.value

    unblocked_3 = seat_svc.unblock_seat_manual(trip.id, 3, admin)
    assert unblocked_3.status == TripSeatStatus.DISPONIBLE.value

    seat_svc.block_seat_manual(
        trip.id, 3, TripSeatBlockRequest(reason="Reserva operativa"), admin
    )

    # CA-157: Deactivate seat #15 in BusService -> seat #15 becomes BLOQUEADO (ASIENTO_INACTIVO_BUS)
    # and reactivating seat #15 restores #15 to DISPONIBLE while leaving #3 MANUAL intact!
    bus_svc = BusService(db_session)
    bus_svc.update_seat_status(coop.id, bus.id, 15, BusSeatStatusUpdate(is_active=False), admin)
    smap = seat_svc.get_seat_map(trip.id, admin)
    by_num = {s.seat_number: s for s in smap.seats}
    assert by_num[15].status == TripSeatStatus.BLOQUEADO.value
    assert by_num[15].block_origin == SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value
    assert by_num[3].block_origin == SeatBlockOrigin.MANUAL.value

    # Cannot manually unblock a seat blocked by ASIENTO_INACTIVO_BUS
    with pytest.raises(HTTPException) as bad_unblock:
        seat_svc.unblock_seat_manual(trip.id, 15, admin)
    assert bad_unblock.value.status_code == 422

    bus_svc.update_seat_status(coop.id, bus.id, 15, BusSeatStatusUpdate(is_active=True), admin)
    smap_after = seat_svc.get_seat_map(trip.id, admin)
    by_num_after = {s.seat_number: s for s in smap_after.seats}
    assert by_num_after[15].status == TripSeatStatus.DISPONIBLE.value
    assert by_num_after[3].status == TripSeatStatus.BLOQUEADO.value
    assert by_num_after[3].block_origin == SeatBlockOrigin.MANUAL.value

    # Deactivating bus seat 3 (which had a MANUAL block) overrides it to ASIENTO_INACTIVO_BUS
    # and prevents unblocking it from the trip while inactive on the bus
    bus_svc.update_seat_status(coop.id, bus.id, 3, BusSeatStatusUpdate(is_active=False), admin)
    by_num_override = {s.seat_number: s for s in seat_svc.get_seat_map(trip.id, admin).seats}
    assert by_num_override[3].status == TripSeatStatus.BLOQUEADO.value
    assert by_num_override[3].block_origin == SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value
    with pytest.raises(HTTPException) as bad_unblock_3:
        seat_svc.unblock_seat_manual(trip.id, 3, admin)
    assert bad_unblock_3.value.status_code == 422
    # Reactivate seat 3 on bus and restore manual block for the remaining test assertions
    bus_svc.update_seat_status(coop.id, bus.id, 3, BusSeatStatusUpdate(is_active=True), admin)
    seat_svc.block_seat_manual(
        trip.id, 3, TripSeatBlockRequest(reason="Reservado para conductor relevo"), admin
    )

    # Block seats 4..32 (29 more seats -> total 30 blocked out of 40 -> 10 non-blocked remaining)
    for num in range(4, 33):
        seat_svc.block_seat_manual(
            trip.id, num, TripSeatBlockRequest(reason="Bloqueo operativo"), admin
        )

    # Attempting to block 31st seat (leaving 9 < 10 non-blocked) is rejected!
    with pytest.raises(HTTPException) as min_exc:
        seat_svc.block_seat_manual(
            trip.id, 33, TripSeatBlockRequest(reason="Excede minimo"), admin
        )
    assert min_exc.value.status_code == 422

    # Once trip departs (effective status EN_CURSO), blocking/unblocking is rejected!
    seat_svc_in_progress = TripSeatService(
        db_session,
        now_provider=lambda: compute_estimated_arrival(dep_future, 10),
    )
    with pytest.raises(HTTPException) as ip_exc:
        seat_svc_in_progress.unblock_seat_manual(trip.id, 3, admin)
    assert ip_exc.value.status_code == 422
