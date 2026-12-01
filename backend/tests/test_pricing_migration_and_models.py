import os
import tempfile
from decimal import Decimal
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from src.models import (
    AuditLog,
    Cooperativa,
    CooperativaFare,
    Locality,
    NationalFare,
    PriceAdjustmentOperation,
    Route,
    RoutePriceHistory,
    TerminalFee,
)


def test_models_import_and_db_constraints(db_session):
    origin = Locality(name="Loja")
    dest = Locality(name="Catamayo")
    db_session.add_all([origin, dest])
    db_session.commit()

    route = Route(
        cooperativa_id=None,
        origin_id=origin.id,
        destination_id=dest.id,
        name="Loja - Catamayo",
        distance_km=Decimal("36.50"),
        estimated_time_minutes=45,
        current_price=Decimal("1.25"),
        is_active=True,
    )
    db_session.add(route)
    db_session.commit()
    assert route.current_price == Decimal("1.25")

    # Reject non-multiple of $0.05 at DB level
    route.current_price = Decimal("0.67")
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Reject out of range ($0.30) at DB level
    route_low = Route(
        cooperativa_id=None,
        origin_id=dest.id,
        destination_id=origin.id,
        name="Catamayo - Loja",
        distance_km=Decimal("36.50"),
        estimated_time_minutes=45,
        current_price=Decimal("0.30"),
        is_active=True,
    )
    db_session.add(route_low)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Cooperative fare case-insensitive uniqueness and percentage range check
    coop = Cooperativa(name="Coop Test", ruc="1190000000001", is_active=True)
    db_session.add(coop)
    db_session.commit()

    fare = CooperativaFare(
        cooperativa_id=coop.id,
        name="Servicio VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("25.00"),
        requires_verification=False,
        is_active=True,
    )
    db_session.add(fare)
    db_session.commit()

    dup_fare = CooperativaFare(
        cooperativa_id=coop.id,
        name="servicio vip",
        adjustment_type="RECARGO",
        percentage=Decimal("30.00"),
        requires_verification=False,
        is_active=True,
    )
    db_session.add(dup_fare)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Verify AuditLog extended columns and PriceAdjustmentOperation / RoutePriceHistory exist
    assert hasattr(AuditLog, "user_role")
    assert hasattr(AuditLog, "operation_id")
    assert hasattr(RoutePriceHistory, "previous_price")
    assert hasattr(PriceAdjustmentOperation, "operation_id")
    assert hasattr(NationalFare, "discount_percentage")
    assert hasattr(TerminalFee, "amount")


def test_alembic_upgrade_and_downgrade_clean_db(monkeypatch):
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
        # Prepare clean baseline schema corresponding to revision c5a9d3e4f1b2
        baseline_eng = create_engine(temp_url)
        with baseline_eng.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE cooperatives (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE localities (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL)"))
            conn.execute(
                text(
                    "CREATE TABLE routes ("
                    "id INTEGER PRIMARY KEY, "
                    "cooperativa_id INTEGER, "
                    "origin_id INTEGER NOT NULL, "
                    "destination_id INTEGER NOT NULL, "
                    "name VARCHAR(200) NOT NULL, "
                    "name_suffix VARCHAR(30), "
                    "distance_km NUMERIC(8,2) NOT NULL, "
                    "estimated_time_minutes INTEGER NOT NULL, "
                    "description VARCHAR(100), "
                    "is_active BOOLEAN NOT NULL DEFAULT 1, "
                    "created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                    "updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE audit_logs ("
                    "id INTEGER PRIMARY KEY, "
                    "user_id INTEGER, "
                    "action VARCHAR(50) NOT NULL, "
                    "module VARCHAR(50) NOT NULL, "
                    "entity VARCHAR(50) NOT NULL, "
                    "entity_id INTEGER, "
                    "result VARCHAR(20) NOT NULL, "
                    "details TEXT, "
                    "created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
            )
        baseline_eng.dispose()

        command.stamp(cfg, "c5a9d3e4f1b2")
        command.upgrade(cfg, "d6b1e5f2a3c4")

        eng = create_engine(temp_url)
        with eng.connect() as conn:
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            assert "route_price_history" in tables
            assert "price_adjustment_operations" in tables
            assert "national_fares" in tables
            assert "terminal_fees" in tables
            assert "cooperativa_fares" in tables

            nat_count = conn.execute(text("SELECT COUNT(*) FROM national_fares")).scalar()
            assert nat_count == 4

            fee_rows = conn.execute(
                text("SELECT code, amount FROM terminal_fees ORDER BY display_order")
            ).fetchall()
            assert len(fee_rows) == 2
            assert Decimal(str(fee_rows[0][1])).quantize(Decimal("0.01")) == Decimal("0.10")
            assert Decimal(str(fee_rows[1][1])).quantize(Decimal("0.01")) == Decimal("0.05")
        eng.dispose()

        command.downgrade(cfg, "-1")

        eng2 = create_engine(temp_url)
        with eng2.connect() as conn:
            inspector = inspect(conn)
            tables_after = set(inspector.get_table_names())
            assert "route_price_history" not in tables_after
            assert "national_fares" not in tables_after
            assert "terminal_fees" not in tables_after
            assert "cooperativa_fares" not in tables_after
            route_cols = {c["name"] for c in inspector.get_columns("routes")}
            assert "current_price" not in route_cols
        eng2.dispose()
    finally:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
