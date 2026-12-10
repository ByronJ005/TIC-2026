from datetime import date, time
from decimal import Decimal
import os
import tempfile

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.trips import (
    FrequencyMode,
    SeatBlockOrigin,
    ServiceCategory,
    TripSeatStatus,
    TripStatus,
    TripType,
)
from src.models import (
    Cooperativa,
    Frequency,
    Locality,
    Route,
    Trip,
    TripSeat,
)


def _seed_coop_and_route(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1190000000001", is_active=True)
    origin = Locality(name="Loja", is_active=True)
    dest = Locality(name="Quito", is_active=True)
    db_session.add_all([coop, origin, dest])
    db_session.flush()

    route = Route(
        cooperativa_id=coop.id,
        origin_id=origin.id,
        destination_id=dest.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=600,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    db_session.add(route)
    db_session.commit()
    return coop, route


def test_frequency_and_trip_partial_unique_indexes_and_checks(db_session):
    coop, route = _seed_coop_and_route(db_session)

    f1 = Frequency(
        cooperativa_id=coop.id,
        route_id=route.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(5, 0),
        end_time=time(21, 0),
        interval_minutes=15,
        weekdays_mask=127,
        valid_from=date(2026, 12, 10),
        service_category=ServiceCategory.NORMAL.value,
        is_active=True,
    )
    db_session.add(f1)
    db_session.commit()

    # Invalid interval (not multiple of 5) rejected by DB check constraint
    bad_freq = Frequency(
        cooperativa_id=coop.id,
        route_id=route.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(6, 0),
        end_time=time(10, 0),
        interval_minutes=12,
        weekdays_mask=127,
        valid_from=date(2026, 12, 10),
    )
    db_session.add(bad_freq)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    slot_0800 = combine_local(date(2026, 12, 10), time(8, 0))
    slot_0830 = combine_local(date(2026, 12, 10), time(8, 30))

    t1 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        frequency_id=f1.id,
        departure_at=slot_0800,
        scheduled_at=slot_0800,
        estimated_arrival_at=compute_estimated_arrival(slot_0800, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(t1)
    db_session.commit()

    # Duplicate active REGULAR at 08:00 NORMAL rejected by operational index
    dup_active = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=slot_0800,
        scheduled_at=slot_0830,
        estimated_arrival_at=compute_estimated_arrival(slot_0800, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(dup_active)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # NORMAL and VIP at 08:00 coexist cleanly
    vip_0800 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=slot_0800,
        scheduled_at=slot_0800,
        estimated_arrival_at=compute_estimated_arrival(slot_0800, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.VIP.value,
    )
    db_session.add(vip_0800)
    db_session.commit()

    # Cancel t1 (08:00 NORMAL): operational slot is freed for rescheduling another trip,
    # BUT scheduled_at slot remains locked against regeneration!
    t1.status = TripStatus.CANCELADO.value
    t1.cancel_reason = "Cancelado por mantenimiento"
    db_session.commit()

    # Regenerating scheduled_at=08:00 NORMAL is rejected by scheduled_slot index
    regen_cancelled = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=slot_0800,
        scheduled_at=slot_0800,
        estimated_arrival_at=compute_estimated_arrival(slot_0800, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(regen_cancelled)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Moving a trip originally scheduled at 08:30 into departure_at=08:00 succeeds!
    rescheduled_into_gap = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=slot_0800,
        scheduled_at=slot_0830,
        estimated_arrival_at=compute_estimated_arrival(slot_0800, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(rescheduled_into_gap)
    db_session.commit()

    # TripSeat block coherence constraint
    seat_ok = TripSeat(
        trip_id=vip_0800.id,
        seat_number=1,
        floor=1,
        status=TripSeatStatus.BLOQUEADO.value,
        block_origin=SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value,
    )
    db_session.add(seat_ok)
    db_session.commit()

    seat_bad = TripSeat(
        trip_id=vip_0800.id,
        seat_number=2,
        floor=1,
        status=TripSeatStatus.BLOQUEADO.value,
        block_origin=None,
    )
    db_session.add(seat_bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_trip_migration_upgrade_and_downgrade(monkeypatch):
    fd, temp_db_path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    temp_url = f"sqlite:///{temp_db_path}"

    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    alembic_ini = os.path.join(backend_dir, "alembic.ini")

    from src.core import config as app_config

    monkeypatch.setattr(app_config.settings, "DATABASE_URL", temp_url)

    cfg = Config(alembic_ini)
    cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    cfg.set_main_option("sqlalchemy.url", temp_url)

    try:
        baseline_eng = create_engine(temp_url)
        with baseline_eng.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE cooperatives (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE localities (id INTEGER PRIMARY KEY)"))
            conn.execute(
                text(
                    "CREATE TABLE routes ("
                    "id INTEGER PRIMARY KEY, "
                    "cooperativa_id INTEGER, "
                    "origin_id INTEGER NOT NULL, "
                    "destination_id INTEGER NOT NULL, "
                    "name VARCHAR(200) NOT NULL, "
                    "distance_km NUMERIC(8,2) NOT NULL, "
                    "estimated_time_minutes INTEGER NOT NULL, "
                    "is_active BOOLEAN NOT NULL DEFAULT 1"
                    ")"
                )
            )
            conn.execute(text("CREATE TABLE cooperativa_fares (id INTEGER PRIMARY KEY)"))
            conn.execute(
                text(
                    "CREATE TABLE buses ("
                    "id INTEGER PRIMARY KEY, "
                    "cooperativa_id INTEGER NOT NULL, "
                    "bus_number INTEGER NOT NULL, "
                    "plate VARCHAR(10) NOT NULL, "
                    "bus_type VARCHAR(20) NOT NULL, "
                    "seat_count INTEGER NOT NULL, "
                    "status VARCHAR(20) NOT NULL DEFAULT 'EN_SERVICIO'"
                    ")"
                )
            )
        baseline_eng.dispose()

        command.stamp(cfg, "f8d3a9b2c1e6")
        command.upgrade(cfg, "a9c4e1b7d2f0")

        eng = create_engine(temp_url)
        with eng.connect() as conn:
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            assert {"frequencies", "trips", "trip_seats"}.issubset(tables)
            route_cols = {c["name"] for c in inspector.get_columns("routes")}
            assert "is_suspended" in route_cols
            assert "suspension_estimated_end" in route_cols
            bus_cols = {c["name"] for c in inspector.get_columns("buses")}
            assert "has_trip_history" in bus_cols
        eng.dispose()

        command.downgrade(cfg, "-1")

        eng2 = create_engine(temp_url)
        with eng2.connect() as conn:
            inspector = inspect(conn)
            tables_after = set(inspector.get_table_names())
            assert "frequencies" not in tables_after
            assert "trips" not in tables_after
            assert "trip_seats" not in tables_after
            route_cols_after = {c["name"] for c in inspector.get_columns("routes")}
            assert "is_suspended" not in route_cols_after
        eng2.dispose()
    finally:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
