import os
import tempfile
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from src.models import Bus, BusSeat, BusStatus, BusType, Cooperativa


def test_bus_and_seat_models_db_constraints(db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1190000000001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="1190000000002", is_active=True)
    db_session.add_all([coop_a, coop_b])
    db_session.commit()

    bus_a = Bus(
        cooperativa_id=coop_a.id,
        bus_number=10,
        plate="LAA-1234",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        first_floor_seat_count=None,
        brand="Hino",
        manufacture_year=2022,
        status=BusStatus.EN_SERVICIO.value,
    )
    db_session.add(bus_a)
    db_session.commit()

    # Same bus_number in another cooperative is allowed
    bus_b = Bus(
        cooperativa_id=coop_b.id,
        bus_number=10,
        plate="PBA-5678",
        bus_type=BusType.DOBLE_PISO.value,
        seat_count=60,
        first_floor_seat_count=16,
        status=BusStatus.EN_SERVICIO.value,
    )
    db_session.add(bus_b)
    db_session.commit()

    # Duplicate bus_number in same cooperative rejected by DB constraint
    dup_num = Bus(
        cooperativa_id=coop_a.id,
        bus_number=10,
        plate="GBA-9999",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
    )
    db_session.add(dup_num)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Duplicate plate globally (case-insensitive) rejected by DB index
    dup_plate = Bus(
        cooperativa_id=coop_b.id,
        bus_number=11,
        plate="laa-1234",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
    )
    db_session.add(dup_plate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Out of range seat structure rejected by DB check constraint
    bad_seats = Bus(
        cooperativa_id=coop_a.id,
        bus_number=12,
        plate="LAA-4321",
        bus_type=BusType.ESTANDAR.value,
        seat_count=50,
    )
    db_session.add(bad_seats)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Duplicate (bus_id, seat_number) rejected by DB unique constraint
    s1 = BusSeat(bus_id=bus_a.id, seat_number=1, floor=1, is_active=True)
    s1_dup = BusSeat(bus_id=bus_a.id, seat_number=1, floor=1, is_active=True)
    db_session.add_all([s1, s1_dup])
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_bus_migration_upgrade_and_downgrade(monkeypatch):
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
            conn.execute(text("CREATE TABLE cooperatives (id INTEGER PRIMARY KEY)"))
        baseline_eng.dispose()

        command.stamp(cfg, "d6b1e5f2a3c4")
        command.upgrade(cfg, "e7c2f8a1b4d5")

        eng = create_engine(temp_url)
        with eng.connect() as conn:
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            assert "buses" in tables
            assert "bus_seats" in tables
        eng.dispose()

        command.downgrade(cfg, "-1")

        eng2 = create_engine(temp_url)
        with eng2.connect() as conn:
            inspector = inspect(conn)
            tables_after = set(inspector.get_table_names())
            assert "buses" not in tables_after
            assert "bus_seats" not in tables_after
        eng2.dispose()
    finally:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
