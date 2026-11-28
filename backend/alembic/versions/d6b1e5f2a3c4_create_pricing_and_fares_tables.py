"""create pricing and fares tables

Revision ID: d6b1e5f2a3c4
Revises: c5a9d3e4f1b2
Create Date: 2026-11-26 11:00:00.000000

"""
from decimal import Decimal
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd6b1e5f2a3c4'
down_revision: Union[str, Sequence[str], None] = 'c5a9d3e4f1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NATIONAL_FARES_LEGAL_BASIS = (
    "Art. 48 de la Ley Orgánica de Transporte Terrestre, Tránsito y Seguridad Vial "
    "y Art. 46 de su Reglamento General"
)
LOTTTSV_URL = (
    "https://www.registrocivil.gob.ec/wp-content/uploads/2015/04/"
    "PUBLICO%20LEY%20ORGANICA%20DE%20TRANSPORTE%20TERRESTRE%20TRANSITO%20Y%20SEGURIDAD%20VIAL.pdf"
)
REGLAMENTO_URL = (
    "https://www.gob.ec/sites/default/files/regulations/2019-12/"
    "REGLAMENTO_A_LA_LEY_DE_TRANSPORTE_TERRESTRE_TRANSITO_Y_SEGURIDAD_VIAL.pdf"
)
TERMINAL_FEE_LEGAL_BASIS = "Art. 42 de la Ordenanza Municipal 0017-2020 del Cantón Loja"
ORDENANZA_URL = "https://www.loja.gob.ec/files/documentos/2020-07/ordenanza_no_0017.pdf"
TERMINAL_FEE_NOTES = (
    "Tasa informativa cobrada directamente al pasajero al ingresar al área de embarque; "
    "no se suma al precio de las reservas ni aplica a rutas que no utilizan el terminal."
)


def upgrade() -> None:
    # 1. Add current_price to routes with CHECK constraint (batch_alter_table for SQLite compatibility)
    with op.batch_alter_table('routes') as batch_op:
        batch_op.add_column(sa.Column('current_price', sa.Numeric(precision=5, scale=2), nullable=True))
        batch_op.create_check_constraint(
            'ck_routes_current_price_valid',
            'current_price IS NULL OR ('
            'current_price >= 0.35 AND current_price <= 99.95 '
            'AND ABS(current_price * 100 - ROUND(current_price * 100)) < 0.0001 '
            'AND (CAST(ROUND(current_price * 100) AS INTEGER) % 5) = 0'
            ')',
        )

    # 2. Extend audit_logs with optional context columns
    with op.batch_alter_table('audit_logs') as batch_op:
        batch_op.add_column(sa.Column('user_role', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('cooperativa_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('operation_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('old_value', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('new_value', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('reason', sa.String(length=250), nullable=True))
        batch_op.create_foreign_key(
            'fk_audit_logs_cooperativa_id',
            'cooperatives',
            ['cooperativa_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_index('ix_audit_logs_cooperativa_id', ['cooperativa_id'], unique=False)
        batch_op.create_index('ix_audit_logs_operation_id', ['operation_id'], unique=False)

    # 3. Create route_price_history table
    op.create_table(
        'route_price_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('route_id', sa.Integer(), nullable=False),
        sa.Column('previous_price', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('new_price', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('change_type', sa.String(length=20), nullable=False),
        sa.Column('percentage', sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column('reason', sa.String(length=150), nullable=True),
        sa.Column('operation_id', sa.String(length=64), nullable=True),
        sa.Column('changed_by_user_id', sa.Integer(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.CheckConstraint(
            "change_type IN ('FIJO', 'PORCENTAJE')",
            name='ck_route_price_history_change_type',
        ),
        sa.CheckConstraint(
            'new_price >= 0.35 AND new_price <= 99.95 '
            'AND ABS(new_price * 100 - ROUND(new_price * 100)) < 0.0001 '
            'AND (CAST(ROUND(new_price * 100) AS INTEGER) % 5) = 0',
            name='ck_route_price_history_new_price_valid',
        ),
        sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['route_id'], ['routes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_route_price_history_id'), 'route_price_history', ['id'], unique=False)
    op.create_index(op.f('ix_route_price_history_route_id'), 'route_price_history', ['route_id'], unique=False)
    op.create_index(op.f('ix_route_price_history_operation_id'), 'route_price_history', ['operation_id'], unique=False)
    op.create_index(
        op.f('ix_route_price_history_changed_by_user_id'),
        'route_price_history',
        ['changed_by_user_id'],
        unique=False,
    )
    op.create_index(
        'ix_route_price_history_route_created',
        'route_price_history',
        ['route_id', sa.text('created_at DESC')],
        unique=False,
    )

    # 4. Create price_adjustment_operations table
    op.create_table(
        'price_adjustment_operations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('operation_id', sa.String(length=64), nullable=False),
        sa.Column('scope', sa.String(length=20), nullable=False),
        sa.Column('cooperativa_id', sa.Integer(), nullable=True),
        sa.Column('percentage', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('affected_routes', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=150), nullable=True),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.CheckConstraint("scope IN ('GENERAL', 'COOPERATIVA')", name='ck_price_adj_ops_scope'),
        sa.CheckConstraint('affected_routes >= 1', name='ck_price_adj_ops_affected_positive'),
        sa.ForeignKeyConstraint(['cooperativa_id'], ['cooperatives.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('operation_id', name='uq_price_adj_ops_operation_id'),
    )
    op.create_index(op.f('ix_price_adjustment_operations_id'), 'price_adjustment_operations', ['id'], unique=False)
    op.create_index(
        op.f('ix_price_adjustment_operations_operation_id'),
        'price_adjustment_operations',
        ['operation_id'],
        unique=True,
    )
    op.create_index(
        op.f('ix_price_adjustment_operations_cooperativa_id'),
        'price_adjustment_operations',
        ['cooperativa_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_price_adjustment_operations_created_by_user_id'),
        'price_adjustment_operations',
        ['created_by_user_id'],
        unique=False,
    )

    # 5. Create national_fares table & seed normative 50% groups
    national_fares_table = op.create_table(
        'national_fares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('discount_percentage', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('legal_basis', sa.String(length=350), nullable=False),
        sa.Column('legal_url', sa.String(length=500), nullable=True),
        sa.Column('secondary_legal_url', sa.String(length=500), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=False, server_default='1'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code', name='uq_national_fares_code'),
    )
    op.create_index(op.f('ix_national_fares_id'), 'national_fares', ['id'], unique=False)
    op.create_index(op.f('ix_national_fares_code'), 'national_fares', ['code'], unique=True)

    op.bulk_insert(
        national_fares_table,
        [
            {
                'code': 'TERCERA_EDAD',
                'name': 'Tercera Edad',
                'discount_percentage': Decimal('50.00'),
                'legal_basis': NATIONAL_FARES_LEGAL_BASIS,
                'legal_url': REGLAMENTO_URL,
                'secondary_legal_url': LOTTTSV_URL,
                'display_order': 1,
            },
            {
                'code': 'DISCAPACIDAD',
                'name': 'Persona con Discapacidad',
                'discount_percentage': Decimal('50.00'),
                'legal_basis': NATIONAL_FARES_LEGAL_BASIS,
                'legal_url': REGLAMENTO_URL,
                'secondary_legal_url': LOTTTSV_URL,
                'display_order': 2,
            },
            {
                'code': 'ESTUDIANTE',
                'name': 'Estudiantes',
                'discount_percentage': Decimal('50.00'),
                'legal_basis': NATIONAL_FARES_LEGAL_BASIS,
                'legal_url': REGLAMENTO_URL,
                'secondary_legal_url': LOTTTSV_URL,
                'display_order': 3,
            },
            {
                'code': 'MENOR_EDAD',
                'name': 'Menores de Edad',
                'discount_percentage': Decimal('50.00'),
                'legal_basis': NATIONAL_FARES_LEGAL_BASIS,
                'legal_url': REGLAMENTO_URL,
                'secondary_legal_url': LOTTTSV_URL,
                'display_order': 4,
            },
        ],
    )

    # 6. Create terminal_fees table & seed Reina de El Cisne de Loja normative rates
    terminal_fees_table = op.create_table(
        'terminal_fees',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('passenger_group', sa.String(length=120), nullable=False),
        sa.Column('amount', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('legal_basis', sa.String(length=350), nullable=False),
        sa.Column('legal_url', sa.String(length=500), nullable=True),
        sa.Column('notes', sa.String(length=350), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=False, server_default='1'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code', name='uq_terminal_fees_code'),
    )
    op.create_index(op.f('ix_terminal_fees_id'), 'terminal_fees', ['id'], unique=False)
    op.create_index(op.f('ix_terminal_fees_code'), 'terminal_fees', ['code'], unique=True)

    op.bulk_insert(
        terminal_fees_table,
        [
            {
                'code': 'INGRESO_GENERAL',
                'name': 'Tasa de ingreso al andén de salida - Terminal Terrestre Reina de El Cisne de Loja',
                'passenger_group': 'Pasajeros generales',
                'amount': Decimal('0.10'),
                'legal_basis': TERMINAL_FEE_LEGAL_BASIS,
                'legal_url': ORDENANZA_URL,
                'notes': TERMINAL_FEE_NOTES,
                'display_order': 1,
            },
            {
                'code': 'INGRESO_EXONERADO',
                'name': 'Tasa de ingreso al andén de salida - Terminal Terrestre Reina de El Cisne de Loja',
                'passenger_group': 'Pasajeros con exoneración del 50%',
                'amount': Decimal('0.05'),
                'legal_basis': TERMINAL_FEE_LEGAL_BASIS,
                'legal_url': ORDENANZA_URL,
                'notes': TERMINAL_FEE_NOTES,
                'display_order': 2,
            },
        ],
    )

    # 7. Create cooperativa_fares table
    op.create_table(
        'cooperativa_fares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cooperativa_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('adjustment_type', sa.String(length=20), nullable=False),
        sa.Column('percentage', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('requires_verification', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('conditions', sa.String(length=200), nullable=True),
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
            'length(trim(name)) >= 1',
            name='ck_cooperativa_fares_name_min_length',
        ),
        sa.CheckConstraint(
            "(adjustment_type = 'DESCUENTO' AND percentage >= 1 AND percentage <= 100) "
            "OR (adjustment_type = 'RECARGO' AND percentage >= 1 AND percentage <= 200)",
            name='ck_cooperativa_fares_type_percentage',
        ),
        sa.ForeignKeyConstraint(['cooperativa_id'], ['cooperatives.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_cooperativa_fares_id'), 'cooperativa_fares', ['id'], unique=False)
    op.create_index(
        op.f('ix_cooperativa_fares_cooperativa_id'),
        'cooperativa_fares',
        ['cooperativa_id'],
        unique=False,
    )
    op.create_index(
        'uq_cooperativa_fares_coop_lower_name',
        'cooperativa_fares',
        ['cooperativa_id', sa.text('lower(name)')],
        unique=True,
    )


def downgrade() -> None:
    # 7. Drop cooperativa_fares
    op.drop_index('uq_cooperativa_fares_coop_lower_name', table_name='cooperativa_fares')
    op.drop_index(op.f('ix_cooperativa_fares_cooperativa_id'), table_name='cooperativa_fares')
    op.drop_index(op.f('ix_cooperativa_fares_id'), table_name='cooperativa_fares')
    op.drop_table('cooperativa_fares')

    # 6. Drop terminal_fees
    op.drop_index(op.f('ix_terminal_fees_code'), table_name='terminal_fees')
    op.drop_index(op.f('ix_terminal_fees_id'), table_name='terminal_fees')
    op.drop_table('terminal_fees')

    # 5. Drop national_fares
    op.drop_index(op.f('ix_national_fares_code'), table_name='national_fares')
    op.drop_index(op.f('ix_national_fares_id'), table_name='national_fares')
    op.drop_table('national_fares')

    # 4. Drop price_adjustment_operations
    op.drop_index(
        op.f('ix_price_adjustment_operations_created_by_user_id'),
        table_name='price_adjustment_operations',
    )
    op.drop_index(
        op.f('ix_price_adjustment_operations_cooperativa_id'),
        table_name='price_adjustment_operations',
    )
    op.drop_index(
        op.f('ix_price_adjustment_operations_operation_id'),
        table_name='price_adjustment_operations',
    )
    op.drop_index(op.f('ix_price_adjustment_operations_id'), table_name='price_adjustment_operations')
    op.drop_table('price_adjustment_operations')

    # 3. Drop route_price_history
    op.drop_index('ix_route_price_history_route_created', table_name='route_price_history')
    op.drop_index(
        op.f('ix_route_price_history_changed_by_user_id'),
        table_name='route_price_history',
    )
    op.drop_index(op.f('ix_route_price_history_operation_id'), table_name='route_price_history')
    op.drop_index(op.f('ix_route_price_history_route_id'), table_name='route_price_history')
    op.drop_index(op.f('ix_route_price_history_id'), table_name='route_price_history')
    op.drop_table('route_price_history')

    # 2. Revert audit_logs columns
    with op.batch_alter_table('audit_logs') as batch_op:
        batch_op.drop_index('ix_audit_logs_operation_id')
        batch_op.drop_index('ix_audit_logs_cooperativa_id')
        batch_op.drop_constraint('fk_audit_logs_cooperativa_id', type_='foreignkey')
        batch_op.drop_column('reason')
        batch_op.drop_column('new_value')
        batch_op.drop_column('old_value')
        batch_op.drop_column('operation_id')
        batch_op.drop_column('cooperativa_id')
        batch_op.drop_column('user_role')

    # 1. Revert routes current_price
    with op.batch_alter_table('routes') as batch_op:
        batch_op.drop_constraint('ck_routes_current_price_valid', type_='check')
        batch_op.drop_column('current_price')
