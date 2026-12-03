"""refine pricing rollback and bus seat ranges

Revision ID: f8d3a9b2c1e6
Revises: e7c2f8a1b4d5
Create Date: 2026-12-02 16:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f8d3a9b2c1e6'
down_revision: Union[str, Sequence[str], None] = 'e7c2f8a1b4d5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Expand route_price_history change_type check constraint to allow 'REVERSION'
    with op.batch_alter_table('route_price_history') as batch_op:
        batch_op.drop_constraint('ck_route_price_history_change_type', type_='check')
        batch_op.create_check_constraint(
            'ck_route_price_history_change_type',
            "change_type IN ('FIJO', 'PORCENTAJE', 'REVERSION')",
        )

    # 2. Add rollback tracking columns to price_adjustment_operations
    with op.batch_alter_table('price_adjustment_operations') as batch_op:
        batch_op.add_column(sa.Column('reverted_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('reverted_by_user_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('revert_reason', sa.String(length=150), nullable=True))
        batch_op.add_column(sa.Column('revert_operation_id', sa.String(length=64), nullable=True))
        batch_op.create_foreign_key(
            'fk_price_adj_ops_reverted_by_user_id',
            'users',
            ['reverted_by_user_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_index(
            'ix_price_adjustment_operations_reverted_by_user_id',
            ['reverted_by_user_id'],
            unique=False,
        )
        batch_op.create_index(
            'ix_price_adjustment_operations_revert_operation_id',
            ['revert_operation_id'],
            unique=True,
        )

    # 3. Update buses structure constraint to Ecuadorian fleet ranges (40-45 ESTANDAR; 43-64 DOBLE_PISO with 12-16 first floor)
    with op.batch_alter_table('buses') as batch_op:
        batch_op.drop_constraint('ck_buses_structure_valid', type_='check')
        batch_op.create_check_constraint(
            'ck_buses_structure_valid',
            "(bus_type = 'ESTANDAR' AND seat_count >= 40 AND seat_count <= 45 AND first_floor_seat_count IS NULL) "
            "OR (bus_type = 'DOBLE_PISO' AND seat_count >= 43 AND seat_count <= 64 "
            "AND first_floor_seat_count IS NOT NULL AND first_floor_seat_count >= 12 "
            "AND first_floor_seat_count <= 16)",
        )

    # 4. Update bus_seats seat_number range max from 80 to 64
    with op.batch_alter_table('bus_seats') as batch_op:
        batch_op.drop_constraint('ck_bus_seats_seat_number_range', type_='check')
        batch_op.create_check_constraint(
            'ck_bus_seats_seat_number_range',
            'seat_number >= 1 AND seat_number <= 64',
        )


def downgrade() -> None:
    with op.batch_alter_table('bus_seats') as batch_op:
        batch_op.drop_constraint('ck_bus_seats_seat_number_range', type_='check')
        batch_op.create_check_constraint(
            'ck_bus_seats_seat_number_range',
            'seat_number >= 1 AND seat_number <= 80',
        )

    with op.batch_alter_table('buses') as batch_op:
        batch_op.drop_constraint('ck_buses_structure_valid', type_='check')
        batch_op.create_check_constraint(
            'ck_buses_structure_valid',
            "(bus_type = 'ESTANDAR' AND seat_count >= 30 AND seat_count <= 45 AND first_floor_seat_count IS NULL) "
            "OR (bus_type = 'DOBLE_PISO' AND seat_count >= 46 AND seat_count <= 80 "
            "AND first_floor_seat_count IS NOT NULL AND first_floor_seat_count >= 1 "
            "AND first_floor_seat_count <= seat_count - 1)",
        )

    with op.batch_alter_table('price_adjustment_operations') as batch_op:
        batch_op.drop_index('ix_price_adjustment_operations_revert_operation_id')
        batch_op.drop_index('ix_price_adjustment_operations_reverted_by_user_id')
        batch_op.drop_constraint('fk_price_adj_ops_reverted_by_user_id', type_='foreignkey')
        batch_op.drop_column('revert_operation_id')
        batch_op.drop_column('revert_reason')
        batch_op.drop_column('reverted_by_user_id')
        batch_op.drop_column('reverted_at')

    with op.batch_alter_table('route_price_history') as batch_op:
        batch_op.drop_constraint('ck_route_price_history_change_type', type_='check')
        batch_op.create_check_constraint(
            'ck_route_price_history_change_type',
            "change_type IN ('FIJO', 'PORCENTAJE')",
        )
