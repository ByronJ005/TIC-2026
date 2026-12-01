"""create buses and bus_seats tables

Revision ID: e7c2f8a1b4d5
Revises: d6b1e5f2a3c4
Create Date: 2026-11-30 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7c2f8a1b4d5'
down_revision: Union[str, Sequence[str], None] = 'd6b1e5f2a3c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'buses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cooperativa_id', sa.Integer(), nullable=False),
        sa.Column('bus_number', sa.Integer(), nullable=False),
        sa.Column('plate', sa.String(length=10), nullable=False),
        sa.Column('bus_type', sa.String(length=20), nullable=False),
        sa.Column('seat_count', sa.Integer(), nullable=False),
        sa.Column('first_floor_seat_count', sa.Integer(), nullable=True),
        sa.Column('brand', sa.String(length=50), nullable=True),
        sa.Column('manufacture_year', sa.Integer(), nullable=True),
        sa.Column(
            'status',
            sa.String(length=20),
            server_default='EN_SERVICIO',
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.CheckConstraint(
            'bus_number >= 1 AND bus_number <= 999',
            name='ck_buses_bus_number_range',
        ),
        sa.CheckConstraint(
            "bus_type IN ('ESTANDAR', 'DOBLE_PISO')",
            name='ck_buses_bus_type_valid',
        ),
        sa.CheckConstraint(
            "status IN ('EN_SERVICIO', 'EN_REPOSO', 'INACTIVO')",
            name='ck_buses_status_valid',
        ),
        sa.CheckConstraint(
            "(bus_type = 'ESTANDAR' AND seat_count >= 30 AND seat_count <= 45 AND first_floor_seat_count IS NULL) "
            "OR (bus_type = 'DOBLE_PISO' AND seat_count >= 46 AND seat_count <= 80 "
            "AND first_floor_seat_count IS NOT NULL AND first_floor_seat_count >= 1 "
            "AND first_floor_seat_count <= seat_count - 1)",
            name='ck_buses_structure_valid',
        ),
        sa.CheckConstraint(
            'manufacture_year IS NULL OR manufacture_year >= 2000',
            name='ck_buses_manufacture_year_min',
        ),
        sa.CheckConstraint(
            'brand IS NULL OR (length(trim(brand)) >= 1 AND length(brand) <= 50)',
            name='ck_buses_brand_length',
        ),
        sa.ForeignKeyConstraint(['cooperativa_id'], ['cooperatives.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cooperativa_id', 'bus_number', name='uq_buses_cooperativa_bus_number'),
    )
    op.create_index(op.f('ix_buses_id'), 'buses', ['id'], unique=False)
    op.create_index(op.f('ix_buses_cooperativa_id'), 'buses', ['cooperativa_id'], unique=False)
    op.create_index(op.f('ix_buses_plate'), 'buses', ['plate'], unique=True)
    op.create_index(op.f('ix_buses_status'), 'buses', ['status'], unique=False)
    op.create_index('uq_buses_upper_plate', 'buses', [sa.text('upper(plate)')], unique=True)

    op.create_table(
        'bus_seats',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('bus_id', sa.Integer(), nullable=False),
        sa.Column('seat_number', sa.Integer(), nullable=False),
        sa.Column('floor', sa.Integer(), server_default='1', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.CheckConstraint(
            'seat_number >= 1 AND seat_number <= 80',
            name='ck_bus_seats_seat_number_range',
        ),
        sa.CheckConstraint(
            'floor IN (1, 2)',
            name='ck_bus_seats_floor_valid',
        ),
        sa.ForeignKeyConstraint(['bus_id'], ['buses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('bus_id', 'seat_number', name='uq_bus_seats_bus_seat_number'),
    )
    op.create_index(op.f('ix_bus_seats_id'), 'bus_seats', ['id'], unique=False)
    op.create_index(op.f('ix_bus_seats_bus_id'), 'bus_seats', ['bus_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_bus_seats_bus_id'), table_name='bus_seats')
    op.drop_index(op.f('ix_bus_seats_id'), table_name='bus_seats')
    op.drop_table('bus_seats')

    op.drop_index('uq_buses_upper_plate', table_name='buses')
    op.drop_index(op.f('ix_buses_status'), table_name='buses')
    op.drop_index(op.f('ix_buses_plate'), table_name='buses')
    op.drop_index(op.f('ix_buses_cooperativa_id'), table_name='buses')
    op.drop_index(op.f('ix_buses_id'), table_name='buses')
    op.drop_table('buses')
