"""create reservations and reservation_passengers tables

Revision ID: b2e7d4c9a1f8
Revises: a9c4e1b7d2f0
Create Date: 2026-12-15 11:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b2e7d4c9a1f8"
down_revision: Union[str, Sequence[str], None] = "a9c4e1b7d2f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    document_type_enum = postgresql.ENUM(
        "CEDULA",
        "PASAPORTE",
        name="document_type_enum",
        create_type=False,
    )

    op.create_table(
        "reservations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("trip_id", sa.Integer(), nullable=False),
        sa.Column("cooperativa_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="RESERVADA",
        ),
        sa.Column("holder_email", sa.String(length=255), nullable=False),
        sa.Column("holder_phone", sa.String(length=10), nullable=False),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("payment_closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('RESERVADA', 'CONFIRMADA', 'CANCELADA', 'EXPIRADA')",
            name="ck_reservations_status_valid",
        ),
        sa.CheckConstraint(
            "seat_count >= 1 AND seat_count <= 6",
            name="ck_reservations_seat_count_range",
        ),
        sa.CheckConstraint(
            "total_amount >= 0",
            name="ck_reservations_total_non_negative",
        ),
        sa.ForeignKeyConstraint(["cooperativa_id"], ["cooperatives.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["trip_id"], ["trips.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_reservations_code"),
    )
    op.create_index("ix_reservations_id", "reservations", ["id"], unique=False)
    op.create_index("ix_reservations_code", "reservations", ["code"], unique=True)
    op.create_index("ix_reservations_user_id", "reservations", ["user_id"], unique=False)
    op.create_index("ix_reservations_trip_id", "reservations", ["trip_id"], unique=False)
    op.create_index(
        "ix_reservations_cooperativa_id",
        "reservations",
        ["cooperativa_id"],
        unique=False,
    )
    op.create_index("ix_reservations_status", "reservations", ["status"], unique=False)
    op.create_index(
        "ix_reservations_payment_closes_at",
        "reservations",
        ["payment_closes_at"],
        unique=False,
    )
    op.create_index(
        "ix_reservations_user_created",
        "reservations",
        ["user_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_reservations_status_payment_closes",
        "reservations",
        ["status", "payment_closes_at"],
        unique=False,
    )

    op.create_table(
        "reservation_passengers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("reservation_id", sa.Integer(), nullable=False),
        sa.Column("trip_seat_id", sa.Integer(), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column("is_holder", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("first_name", sa.String(length=50), nullable=False),
        sa.Column("last_name", sa.String(length=50), nullable=False),
        sa.Column("document_type", document_type_enum, nullable=False),
        sa.Column("document_number", sa.String(length=50), nullable=False),
        sa.Column(
            "fare_source",
            sa.String(length=20),
            nullable=False,
            server_default="REGULAR",
        ),
        sa.Column("national_fare_id", sa.Integer(), nullable=True),
        sa.Column("cooperativa_fare_id", sa.Integer(), nullable=True),
        sa.Column("fare_name", sa.String(length=100), nullable=False),
        sa.Column(
            "discount_percentage",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "requires_verification",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("fare_conditions", sa.String(length=200), nullable=True),
        sa.Column("base_price", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("final_price", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "fare_source IN ('REGULAR', 'NATIONAL', 'COOPERATIVA')",
            name="ck_reservation_passengers_fare_source_valid",
        ),
        sa.CheckConstraint(
            "discount_percentage >= 0 AND discount_percentage <= 100",
            name="ck_reservation_passengers_discount_range",
        ),
        sa.CheckConstraint(
            "base_price >= 0 AND final_price >= 0",
            name="ck_reservation_passengers_prices_non_negative",
        ),
        sa.ForeignKeyConstraint(
            ["cooperativa_fare_id"],
            ["cooperativa_fares.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["national_fare_id"],
            ["national_fares.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["reservations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trip_seat_id"],
            ["trip_seats.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "reservation_id",
            "trip_seat_id",
            name="uq_reservation_passengers_reservation_seat",
        ),
        sa.UniqueConstraint(
            "reservation_id",
            "document_type",
            "document_number",
            name="uq_reservation_passengers_reservation_document",
        ),
    )
    op.create_index(
        "ix_reservation_passengers_id",
        "reservation_passengers",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_reservation_passengers_reservation_id",
        "reservation_passengers",
        ["reservation_id"],
        unique=False,
    )
    op.create_index(
        "ix_reservation_passengers_trip_seat_id",
        "reservation_passengers",
        ["trip_seat_id"],
        unique=False,
    )
    op.create_index(
        "ix_reservation_passengers_national_fare_id",
        "reservation_passengers",
        ["national_fare_id"],
        unique=False,
    )
    op.create_index(
        "ix_reservation_passengers_cooperativa_fare_id",
        "reservation_passengers",
        ["cooperativa_fare_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("reservation_passengers")
    op.drop_table("reservations")
