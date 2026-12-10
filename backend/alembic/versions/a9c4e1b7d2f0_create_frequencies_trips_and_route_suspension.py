"""create frequencies trips trip_seats and route suspension

Revision ID: a9c4e1b7d2f0
Revises: f8d3a9b2c1e6
Create Date: 2026-12-03 19:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a9c4e1b7d2f0"
down_revision: Union[str, Sequence[str], None] = "f8d3a9b2c1e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add route suspension columns
    with op.batch_alter_table("routes") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_suspended",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column("suspended_reason", sa.String(length=200), nullable=True)
        )
        batch_op.add_column(
            sa.Column("suspension_estimated_end", sa.Date(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("suspended_by_user_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_routes_suspended_by_user_id",
            "users",
            ["suspended_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 2. Add permanent trip history flag to buses
    with op.batch_alter_table("buses") as batch_op:
        batch_op.add_column(
            sa.Column(
                "has_trip_history",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    # 3. Create frequencies table
    op.create_table(
        "frequencies",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("cooperativa_id", sa.Integer(), nullable=False),
        sa.Column("route_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("departure_time", sa.Time(), nullable=True),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("interval_minutes", sa.Integer(), nullable=True),
        sa.Column("weekdays_mask", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column(
            "service_category",
            sa.String(length=20),
            nullable=False,
            server_default="NORMAL",
        ),
        sa.Column("surcharge_fare_id", sa.Integer(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["cooperativa_id"], ["cooperatives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["route_id"], ["routes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["surcharge_fare_id"], ["cooperativa_fares.id"], ondelete="SET NULL"
        ),
        sa.CheckConstraint(
            "mode IN ('HORA_FIJA', 'INTERVALO')",
            name="ck_frequencies_mode_valid",
        ),
        sa.CheckConstraint(
            "service_category IN ('NORMAL', 'VIP')",
            name="ck_frequencies_service_category_valid",
        ),
        sa.CheckConstraint(
            "weekdays_mask >= 1 AND weekdays_mask <= 127",
            name="ck_frequencies_weekdays_mask_range",
        ),
        sa.CheckConstraint(
            "valid_until IS NULL OR valid_until >= valid_from",
            name="ck_frequencies_validity_range",
        ),
        sa.CheckConstraint(
            "(mode = 'HORA_FIJA' AND departure_time IS NOT NULL "
            "AND start_time IS NULL AND end_time IS NULL AND interval_minutes IS NULL) "
            "OR (mode = 'INTERVALO' AND departure_time IS NULL "
            "AND start_time IS NOT NULL AND end_time IS NOT NULL "
            "AND interval_minutes IS NOT NULL "
            "AND interval_minutes >= 10 AND interval_minutes <= 120 "
            "AND (interval_minutes % 5) = 0 AND end_time > start_time)",
            name="ck_frequencies_schedule_valid",
        ),
    )
    op.create_index("ix_frequencies_id", "frequencies", ["id"], unique=False)
    op.create_index(
        "ix_frequencies_cooperativa_id", "frequencies", ["cooperativa_id"], unique=False
    )
    op.create_index("ix_frequencies_route_id", "frequencies", ["route_id"], unique=False)
    op.create_index(
        "ix_frequencies_surcharge_fare_id",
        "frequencies",
        ["surcharge_fare_id"],
        unique=False,
    )
    op.create_index("ix_frequencies_is_active", "frequencies", ["is_active"], unique=False)
    op.create_index(
        "uq_frequencies_active_fixed",
        "frequencies",
        [
            "cooperativa_id",
            "route_id",
            "mode",
            "departure_time",
            "weekdays_mask",
            "service_category",
        ],
        unique=True,
        postgresql_where=sa.text("is_active = true AND mode = 'HORA_FIJA'"),
        sqlite_where=sa.text("is_active = 1 AND mode = 'HORA_FIJA'"),
    )
    op.create_index(
        "uq_frequencies_active_interval",
        "frequencies",
        [
            "cooperativa_id",
            "route_id",
            "mode",
            "start_time",
            "end_time",
            "interval_minutes",
            "weekdays_mask",
            "service_category",
        ],
        unique=True,
        postgresql_where=sa.text("is_active = true AND mode = 'INTERVALO'"),
        sqlite_where=sa.text("is_active = 1 AND mode = 'INTERVALO'"),
    )

    # 4. Create trips table
    op.create_table(
        "trips",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("cooperativa_id", sa.Integer(), nullable=False),
        sa.Column("route_id", sa.Integer(), nullable=False),
        sa.Column("frequency_id", sa.Integer(), nullable=True),
        sa.Column("origin_trip_id", sa.Integer(), nullable=True),
        sa.Column("paired_trip_id", sa.Integer(), nullable=True),
        sa.Column("bus_id", sa.Integer(), nullable=True),
        sa.Column("original_bus_id", sa.Integer(), nullable=True),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("estimated_arrival_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trip_type", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="PENDIENTE_BUS",
        ),
        sa.Column(
            "service_category",
            sa.String(length=20),
            nullable=False,
            server_default="NORMAL",
        ),
        sa.Column("surcharge_fare_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("affected_cause", sa.String(length=30), nullable=True),
        sa.Column("cancel_reason", sa.String(length=200), nullable=True),
        sa.Column("generation_batch_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["cooperativa_id"], ["cooperatives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["route_id"], ["routes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["frequency_id"], ["frequencies.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["origin_trip_id"], ["trips.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["paired_trip_id"], ["trips.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["bus_id"], ["buses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["original_bus_id"], ["buses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["surcharge_fare_id"], ["cooperativa_fares.id"], ondelete="SET NULL"
        ),
        sa.CheckConstraint(
            "trip_type IN ('REGULAR', 'EXTRA', 'REFUERZO')",
            name="ck_trips_trip_type_valid",
        ),
        sa.CheckConstraint(
            "status IN ('PENDIENTE_BUS', 'PROGRAMADO', 'EN_CURSO', 'FINALIZADO', "
            "'PENDIENTE_REPROGRAMACION', 'INTERRUMPIDO', 'CANCELADO')",
            name="ck_trips_status_valid",
        ),
        sa.CheckConstraint(
            "service_category IN ('NORMAL', 'VIP')",
            name="ck_trips_service_category_valid",
        ),
        sa.CheckConstraint(
            "affected_cause IS NULL OR affected_cause IN ('BAJA_BUS', 'SUSPENSION_RUTA')",
            name="ck_trips_affected_cause_valid",
        ),
        sa.CheckConstraint(
            "estimated_arrival_at > departure_at",
            name="ck_trips_arrival_after_departure",
        ),
        sa.CheckConstraint(
            "paired_trip_id IS NULL OR paired_trip_id <> id",
            name="ck_trips_not_self_paired",
        ),
        sa.CheckConstraint(
            "(trip_type = 'REFUERZO' AND origin_trip_id IS NOT NULL) "
            "OR (trip_type <> 'REFUERZO' AND origin_trip_id IS NULL)",
            name="ck_trips_refuerzo_origin_coherence",
        ),
    )
    op.create_index("ix_trips_id", "trips", ["id"], unique=False)
    op.create_index("ix_trips_cooperativa_id", "trips", ["cooperativa_id"], unique=False)
    op.create_index("ix_trips_route_id", "trips", ["route_id"], unique=False)
    op.create_index("ix_trips_frequency_id", "trips", ["frequency_id"], unique=False)
    op.create_index("ix_trips_origin_trip_id", "trips", ["origin_trip_id"], unique=False)
    op.create_index("ix_trips_paired_trip_id", "trips", ["paired_trip_id"], unique=True)
    op.create_index("ix_trips_bus_id", "trips", ["bus_id"], unique=False)
    op.create_index(
        "ix_trips_original_bus_id", "trips", ["original_bus_id"], unique=False
    )
    op.create_index("ix_trips_departure_at", "trips", ["departure_at"], unique=False)
    op.create_index("ix_trips_scheduled_at", "trips", ["scheduled_at"], unique=False)
    op.create_index("ix_trips_status", "trips", ["status"], unique=False)
    op.create_index(
        "ix_trips_surcharge_fare_id", "trips", ["surcharge_fare_id"], unique=False
    )
    op.create_index(
        "ix_trips_generation_batch_id", "trips", ["generation_batch_id"], unique=False
    )
    op.create_index(
        "uq_trips_regular_operational",
        "trips",
        ["cooperativa_id", "route_id", "departure_at", "service_category"],
        unique=True,
        postgresql_where=sa.text("trip_type = 'REGULAR' AND status <> 'CANCELADO'"),
        sqlite_where=sa.text("trip_type = 'REGULAR' AND status <> 'CANCELADO'"),
    )
    op.create_index(
        "uq_trips_regular_scheduled_slot",
        "trips",
        ["cooperativa_id", "route_id", "scheduled_at", "service_category"],
        unique=True,
        postgresql_where=sa.text("trip_type = 'REGULAR'"),
        sqlite_where=sa.text("trip_type = 'REGULAR'"),
    )

    # PostgreSQL exclusion constraint for non-overlapping bus intervals [departure_at, estimated_arrival_at)
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute(
            "ALTER TABLE trips ADD CONSTRAINT ex_trips_bus_no_overlap "
            "EXCLUDE USING gist ("
            "bus_id WITH =, "
            "tstzrange(departure_at, estimated_arrival_at, '[)') WITH &&"
            ") WHERE (bus_id IS NOT NULL AND status IN ('PROGRAMADO', 'EN_CURSO'))"
        )

    # 5. Create trip_seats table
    op.create_table(
        "trip_seats",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column("floor", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="DISPONIBLE",
        ),
        sa.Column("block_reason", sa.String(length=200), nullable=True),
        sa.Column("block_origin", sa.String(length=30), nullable=True),
        sa.Column("blocked_by_user_id", sa.Integer(), nullable=True),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["trip_id"], ["trips.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["blocked_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.UniqueConstraint(
            "trip_id", "seat_number", name="uq_trip_seats_trip_seat_number"
        ),
        sa.CheckConstraint(
            "seat_number >= 1 AND seat_number <= 64",
            name="ck_trip_seats_seat_number_range",
        ),
        sa.CheckConstraint("floor IN (1, 2)", name="ck_trip_seats_floor_valid"),
        sa.CheckConstraint(
            "status IN ('DISPONIBLE', 'RESERVADO', 'VENDIDO', 'BLOQUEADO')",
            name="ck_trip_seats_status_valid",
        ),
        sa.CheckConstraint(
            "block_origin IS NULL OR block_origin IN ('MANUAL', 'ASIENTO_INACTIVO_BUS')",
            name="ck_trip_seats_block_origin_valid",
        ),
        sa.CheckConstraint(
            "(status = 'BLOQUEADO' AND block_origin IS NOT NULL) "
            "OR (status <> 'BLOQUEADO' AND block_origin IS NULL)",
            name="ck_trip_seats_block_coherence",
        ),
    )
    op.create_index("ix_trip_seats_id", "trip_seats", ["id"], unique=False)
    op.create_index("ix_trip_seats_trip_id", "trip_seats", ["trip_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_trip_seats_trip_id", table_name="trip_seats")
    op.drop_index("ix_trip_seats_id", table_name="trip_seats")
    op.drop_table("trip_seats")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(
            sa.text(
                "ALTER TABLE trips DROP CONSTRAINT IF EXISTS ex_trips_bus_no_overlap"
            )
        )

    op.drop_index("uq_trips_regular_scheduled_slot", table_name="trips")
    op.drop_index("uq_trips_regular_operational", table_name="trips")
    op.drop_index("ix_trips_generation_batch_id", table_name="trips")
    op.drop_index("ix_trips_surcharge_fare_id", table_name="trips")
    op.drop_index("ix_trips_status", table_name="trips")
    op.drop_index("ix_trips_scheduled_at", table_name="trips")
    op.drop_index("ix_trips_departure_at", table_name="trips")
    op.drop_index("ix_trips_original_bus_id", table_name="trips")
    op.drop_index("ix_trips_bus_id", table_name="trips")
    op.drop_index("ix_trips_paired_trip_id", table_name="trips")
    op.drop_index("ix_trips_origin_trip_id", table_name="trips")
    op.drop_index("ix_trips_frequency_id", table_name="trips")
    op.drop_index("ix_trips_route_id", table_name="trips")
    op.drop_index("ix_trips_cooperativa_id", table_name="trips")
    op.drop_index("ix_trips_id", table_name="trips")
    op.drop_table("trips")

    op.drop_index("uq_frequencies_active_interval", table_name="frequencies")
    op.drop_index("uq_frequencies_active_fixed", table_name="frequencies")
    op.drop_index("ix_frequencies_is_active", table_name="frequencies")
    op.drop_index("ix_frequencies_surcharge_fare_id", table_name="frequencies")
    op.drop_index("ix_frequencies_route_id", table_name="frequencies")
    op.drop_index("ix_frequencies_cooperativa_id", table_name="frequencies")
    op.drop_index("ix_frequencies_id", table_name="frequencies")
    op.drop_table("frequencies")

    with op.batch_alter_table("buses") as batch_op:
        batch_op.drop_column("has_trip_history")

    with op.batch_alter_table("routes") as batch_op:
        batch_op.drop_constraint("fk_routes_suspended_by_user_id", type_="foreignkey")
        batch_op.drop_column("suspended_by_user_id")
        batch_op.drop_column("suspended_at")
        batch_op.drop_column("suspension_estimated_end")
        batch_op.drop_column("suspended_reason")
        batch_op.drop_column("is_suspended")
