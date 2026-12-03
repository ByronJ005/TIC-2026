import json
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.models.audit_log import AuditLog
from src.models.bus import Bus, BusSeat
from src.models.cooperativa import Cooperativa
from src.models.user import DocumentType, User, UserRole
from src.schemas.bus_schemas import (
    BusBatchCreate,
    BusBatchRowInput,
    BusCreate,
    BusSeatStatusUpdate,
    BusStatusUpdate,
    BusUpdate,
)
from src.services.bus_service import AUDIT_MODULE_BUSES, BusService
from tests.test_bus_guard import FakeBusGuard


def _setup_actors(db_session):
    coop1 = Cooperativa(name="Coop Loja", ruc="1190000000001", is_active=True)
    coop2 = Cooperativa(name="Coop Cariamanga", ruc="1190000000002", is_active=True)
    db_session.add_all([coop1, coop2])
    db_session.flush()

    admin1 = User(
        document_type=DocumentType.CEDULA,
        document_number="1104680135",
        first_name="Ana",
        last_name="Admin",
        email="ana@cooploja.com",
        hashed_password="hashed_secret_password_not_logged",
        cooperativa_id=coop1.id,
        roles=[UserRole.PASAJERO, UserRole.ADMIN_COOPERATIVA],
    )
    admin2 = User(
        document_type=DocumentType.CEDULA,
        document_number="1710034065",
        first_name="Luis",
        last_name="Otro",
        email="luis@coop2.com",
        hashed_password="hashed_secret_password_not_logged",
        cooperativa_id=coop2.id,
        roles=[UserRole.PASAJERO, UserRole.ADMIN_COOPERATIVA],
    )
    db_session.add_all([admin1, admin2])
    db_session.commit()
    return coop1, coop2, admin1, admin2


def test_create_bus_estandar_and_doble_piso_with_uniqueness_and_audit(db_session):
    coop1, coop2, admin1, admin2 = _setup_actors(db_session)
    service = BusService(db_session)

    created = service.create_bus(
        cooperativa_id=coop1.id,
        data=BusCreate(
            bus_number=7,
            plate="  laa-1234 ",
            bus_type="ESTANDAR",
            seat_count=40,
            brand="Hino",
            manufacture_year=2023,
        ),
        current_user=admin1,
    )
    assert created.status == "EN_SERVICIO"
    assert created.plate == "LAA-1234"
    assert created.seat_count == 40
    assert created.active_seats_count == 40
    assert created.structure_locked is False

    doble = service.create_bus(
        cooperativa_id=coop2.id,
        data=BusCreate(
            bus_number=7,  # Same bus_number allowed in another cooperative
            plate="PBA-5678",
            bus_type="DOBLE_PISO",
            seat_count=50,
            first_floor_seat_count=16,
        ),
        current_user=admin2,
    )
    assert doble.bus_number == 7
    seat_map = service.list_seats(coop2.id, doble.id, admin2)
    assert len([s for s in seat_map.seats if s.floor == 1]) == 16
    assert len([s for s in seat_map.seats if s.floor == 2]) == 34

    # Deactivate bus #7 in coop1, then try to reuse #7 in coop1 -> must still reject!
    service.change_status(coop1.id, created.id, BusStatusUpdate(status="INACTIVO"), admin1)
    with pytest.raises(HTTPException) as exc_num:
        service.create_bus(
            cooperativa_id=coop1.id,
            data=BusCreate(
                bus_number=7,
                plate="GBA-0001",
                bus_type="ESTANDAR",
                seat_count=40,
            ),
            current_user=admin1,
        )
    assert exc_num.value.status_code == 409

    # Reuse plate of inactive bus from coop1 in coop2 -> must reject globally!
    with pytest.raises(HTTPException) as exc_plate:
        service.create_bus(
            cooperativa_id=coop2.id,
            data=BusCreate(
                bus_number=8,
                plate="laa-1234",
                bus_type="ESTANDAR",
                seat_count=40,
            ),
            current_user=admin2,
        )
    assert exc_plate.value.status_code == 409

    # Verify audit records exist and contain no sensitive password data
    logs = db_session.query(AuditLog).filter(AuditLog.module == AUDIT_MODULE_BUSES).all()
    assert len(logs) >= 5
    for log in logs:
        assert "hashed_secret_password_not_logged" not in (log.details or "")
        assert "hashed_secret_password_not_logged" not in (log.new_value or "")


def test_ownership_isolation_returns_403_and_audits_rejection(db_session):
    coop1, coop2, admin1, admin2 = _setup_actors(db_session)
    service = BusService(db_session)

    bus1 = service.create_bus(
        cooperativa_id=coop1.id,
        data=BusCreate(bus_number=1, plate="LAA-1111", bus_type="ESTANDAR", seat_count=42),
        current_user=admin1,
    )

    with pytest.raises(HTTPException) as exc_get:
        service.get_bus(coop2.id, bus1.id, admin2)
    assert exc_get.value.status_code == 403

    with pytest.raises(HTTPException) as exc_seats:
        service.list_seats(coop2.id, bus1.id, admin2)
    assert exc_seats.value.status_code == 403

    rejected = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == AUDIT_MODULE_BUSES, AuditLog.result == "REJECTED")
        .all()
    )
    assert len(rejected) == 2


def test_update_bus_inactive_preserved_structure_sync_and_lock(db_session):
    coop1, _, admin1, _ = _setup_actors(db_session)
    service = BusService(db_session)

    bus = service.create_bus(
        cooperativa_id=coop1.id,
        data=BusCreate(
            bus_number=20,
            plate="LAA-2020",
            bus_type="DOBLE_PISO",
            seat_count=50,
            first_floor_seat_count=12,
            brand="Scania",
            manufacture_year=2020,
        ),
        current_user=admin1,
    )

    # Deactivate seat #14 (floor 2) and seat #50 (tail)
    service.update_seat_status(coop1.id, bus.id, 14, BusSeatStatusUpdate(is_active=False), admin1)
    service.update_seat_status(coop1.id, bus.id, 50, BusSeatStatusUpdate(is_active=False), admin1)

    # Deactivate bus itself -> editing an INACTIVO bus must keep it INACTIVO
    service.change_status(coop1.id, bus.id, BusStatusUpdate(status="INACTIVO"), admin1)

    updated = service.update_bus(
        cooperativa_id=coop1.id,
        bus_id=bus.id,
        data=BusUpdate(
            bus_number=21,
            plate="LAA-2121",
            brand="Volvo",
            manufacture_year=2021,
            bus_type="DOBLE_PISO",
            seat_count=48,  # Reduces 49, 50; changes first_floor from 12 -> 16
            first_floor_seat_count=16,
        ),
        current_user=admin1,
    )
    assert updated.status == "INACTIVO"
    assert updated.seat_count == 48
    assert updated.active_seats_count == 47  # Only #14 remains inactive

    seat_map = service.list_seats(coop1.id, bus.id, admin1)
    seat_14 = next(s for s in seat_map.seats if s.seat_number == 14)
    assert seat_14.is_active is False
    assert seat_14.floor == 1

    # Verify audit recorded removed seats (#49 active, #50 inactive)
    sync_log = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "SYNC_BUS_SEATS_STRUCTURE")
        .one()
    )
    old_data = json.loads(sync_log.old_value)
    assert old_data["removed_seats"] == [
        {"seat_number": 49, "floor": 2, "is_active": True},
        {"seat_number": 50, "floor": 2, "is_active": False},
    ]

    # Now inject guard with historical trip -> structure locked, descriptive fields editable
    locked_service = BusService(db_session, trip_guard=FakeBusGuard(has_history=True))
    with pytest.raises(HTTPException) as exc_lock:
        locked_service.update_bus(
            cooperativa_id=coop1.id,
            bus_id=bus.id,
            data=BusUpdate(
                bus_number=21,
                plate="LAA-2121",
                bus_type="ESTANDAR",
                seat_count=40,
            ),
            current_user=admin1,
        )
    assert exc_lock.value.status_code == 409

    # Descriptive update with unchanged structure succeeds even when locked
    desc_updated = locked_service.update_bus(
        cooperativa_id=coop1.id,
        bus_id=bus.id,
        data=BusUpdate(
            bus_number=22,
            plate="LAA-2222",
            brand="Mercedes",
            manufacture_year=2024,
        ),
        current_user=admin1,
    )
    assert desc_updated.bus_number == 22
    assert desc_updated.structure_locked is True


def test_batch_registration_atomicity_and_rollback_audit(db_session, monkeypatch):
    coop1, _, admin1, _ = _setup_actors(db_session)
    service = BusService(db_session)

    # Valid batch of 3 buses (mixed ESTANDAR and DOBLE_PISO)
    batch_res = service.create_buses_batch(
        cooperativa_id=coop1.id,
        data=BusBatchCreate(
            initial_bus_number=10,
            items=[
                BusBatchRowInput(bus_number=10, plate="LAA-1010", bus_type="ESTANDAR", seat_count=40),
                BusBatchRowInput(
                    bus_number=11,
                    plate="LAA-1011",
                    bus_type="DOBLE_PISO",
                    seat_count=60,
                    first_floor_seat_count=16,
                ),
                BusBatchRowInput(bus_number=12, plate="LAA-1012", bus_type="ESTANDAR", seat_count=42),
            ],
        ),
        current_user=admin1,
    )
    assert batch_res.created_count == 3
    success_logs = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.action == "CREATE_BUS_BATCH",
            AuditLog.operation_id == batch_res.operation_id,
            AuditLog.result == "SUCCESS",
        )
        .all()
    )
    assert len(success_logs) == 3

    # Invalid batch: row 0 valid, row 1 duplicate plate in DB, row 2 & 3 duplicate bus_number in batch
    with pytest.raises(HTTPException) as exc_invalid:
        service.create_buses_batch(
            cooperativa_id=coop1.id,
            data=BusBatchCreate(
                items=[
                    BusBatchRowInput(bus_number=20, plate="PBA-2001", bus_type="ESTANDAR", seat_count=40),
                    BusBatchRowInput(bus_number=21, plate="laa-1010", bus_type="ESTANDAR", seat_count=40),
                    BusBatchRowInput(bus_number=22, plate="PBA-2003", bus_type="ESTANDAR", seat_count=40),
                    BusBatchRowInput(bus_number=22, plate="PBA-2004", bus_type="ESTANDAR", seat_count=40),
                ]
            ),
            current_user=admin1,
        )
    assert exc_invalid.value.status_code == 422
    row_errors = exc_invalid.value.detail["row_errors"]
    assert [r["row_index"] for r in row_errors] == [1, 2, 3]
    # Atomicity: row 0 (bus #20) was NOT saved
    assert db_session.query(Bus).filter(Bus.cooperativa_id == coop1.id).count() == 3

    # Simulate unexpected IntegrityError at commit time -> zero partial success logs, 1 REJECTED log
    before_success = (
        db_session.query(AuditLog).filter(AuditLog.result == "SUCCESS").count()
    )

    orig_commit = db_session.commit

    def _boom_commit():
        monkeypatch.setattr(db_session, "commit", orig_commit)
        raise IntegrityError("stmt", {}, Exception("simulated race"))

    monkeypatch.setattr(db_session, "commit", _boom_commit)
    with pytest.raises(HTTPException) as exc_race:
        service.create_buses_batch(
            cooperativa_id=coop1.id,
            data=BusBatchCreate(
                items=[
                    BusBatchRowInput(bus_number=30, plate="GBA-3001", bus_type="ESTANDAR", seat_count=40),
                ]
            ),
            current_user=admin1,
        )
    assert exc_race.value.status_code == 422
    assert db_session.query(Bus).filter(Bus.bus_number == 30).count() == 0
    assert db_session.query(AuditLog).filter(AuditLog.result == "SUCCESS").count() == before_success


def test_status_transitions_deactivation_guard_and_reactivation(db_session):
    coop1, _, admin1, _ = _setup_actors(db_session)
    service = BusService(db_session)

    bus = service.create_bus(
        cooperativa_id=coop1.id,
        data=BusCreate(bus_number=5, plate="LAA-5005", bus_type="ESTANDAR", seat_count=40),
        current_user=admin1,
    )

    # EN_SERVICIO -> EN_REPOSO
    reposo = service.change_status(coop1.id, bus.id, BusStatusUpdate(status="EN_REPOSO"), admin1)
    assert reposo.status == "EN_REPOSO"

    # Guard with in-progress trip blocks deactivation
    in_progress_service = BusService(
        db_session,
        trip_guard=FakeBusGuard(in_progress=True),
    )
    impact_blocked = in_progress_service.get_deactivation_impact(coop1.id, bus.id, admin1)
    assert impact_blocked.can_deactivate is False
    with pytest.raises(HTTPException) as exc_in_prog:
        in_progress_service.change_status(
            coop1.id,
            bus.id,
            BusStatusUpdate(status="INACTIVO"),
            admin1,
        )
    assert exc_in_prog.value.status_code == 409

    # Guard with future trips reports counts and allows deactivation
    future_service = BusService(
        db_session,
        trip_guard=FakeBusGuard(future_trips=4, affected_reservations=25),
    )
    impact_future = future_service.get_deactivation_impact(coop1.id, bus.id, admin1)
    assert impact_future.can_deactivate is True
    assert impact_future.future_trips_count == 4
    assert impact_future.affected_reservations_count == 25

    inactive = future_service.change_status(
        coop1.id,
        bus.id,
        BusStatusUpdate(status="INACTIVO"),
        admin1,
    )
    assert inactive.status == "INACTIVO"

    # Reactivating without choosing EN_SERVICIO or EN_REPOSO is rejected
    with pytest.raises(HTTPException) as exc_no_target:
        service.change_status(coop1.id, bus.id, BusStatusUpdate(status=None), admin1)
    assert exc_no_target.value.status_code == 422

    with pytest.raises(HTTPException) as exc_still_inactive:
        service.change_status(coop1.id, bus.id, BusStatusUpdate(status="INACTIVO"), admin1)
    assert exc_still_inactive.value.status_code == 422

    # Reactivating choosing EN_REPOSO succeeds
    reactivated = service.change_status(
        coop1.id,
        bus.id,
        BusStatusUpdate(status="EN_REPOSO"),
        admin1,
    )
    assert reactivated.status == "EN_REPOSO"


def test_seat_deactivation_exact_minimum_10_and_reserved_seat_guard(db_session, monkeypatch):
    coop1, _, admin1, _ = _setup_actors(db_session)
    service = BusService(db_session, trip_guard=FakeBusGuard(reserved_seats={1}))

    bus = service.create_bus(
        cooperativa_id=coop1.id,
        data=BusCreate(bus_number=9, plate="LAA-9009", bus_type="ESTANDAR", seat_count=40),
        current_user=admin1,
    )

    # Seat #1 has active reservation -> blocked
    with pytest.raises(HTTPException) as exc_res:
        service.update_seat_status(coop1.id, bus.id, 1, BusSeatStatusUpdate(is_active=False), admin1)
    assert exc_res.value.status_code == 409

    # Deactivate 30 seats (#11..#40) leaving exact minimum of 10 active seats (#1..#10)
    for seat_num in range(11, 41):
        res = service.update_seat_status(
            coop1.id,
            bus.id,
            seat_num,
            BusSeatStatusUpdate(is_active=False),
            admin1,
        )
        assert res.is_active is False

    seat_map = service.list_seats(coop1.id, bus.id, admin1)
    assert seat_map.active_seats_count == 10

    # Attempting to deactivate seat #10 (would leave 9 active) -> blocked with 422!
    with pytest.raises(HTTPException) as exc_min:
        service.update_seat_status(
            coop1.id,
            bus.id,
            10,
            BusSeatStatusUpdate(is_active=False),
            admin1,
        )
    assert exc_min.value.status_code == 422
    assert "mínimo de 10 asientos activos" in exc_min.value.detail

    # Reactivate seat #11 -> active becomes 11
    react = service.update_seat_status(
        coop1.id,
        bus.id,
        11,
        BusSeatStatusUpdate(is_active=True),
        admin1,
    )
    assert react.is_active is True

    # Simulate unexpected SQLAlchemyError -> records ERROR audit entry
    orig_commit = db_session.commit

    def _db_error():
        monkeypatch.setattr(db_session, "commit", orig_commit)
        raise SQLAlchemyError("disk error")

    monkeypatch.setattr(db_session, "commit", _db_error)
    with pytest.raises(HTTPException) as exc_500:
        service.update_seat_status(
            coop1.id,
            bus.id,
            11,
            BusSeatStatusUpdate(is_active=False),
            admin1,
        )
    assert exc_500.value.status_code == 500
    err_logs = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == AUDIT_MODULE_BUSES, AuditLog.result == "ERROR")
        .all()
    )
    assert len(err_logs) == 1
