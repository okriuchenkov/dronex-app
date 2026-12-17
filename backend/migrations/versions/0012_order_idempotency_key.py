"""orders.idempotency_key: one order per checkout

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'


def upgrade() -> None:
    op.add_column('orders', sa.Column('idempotency_key', sa.UUID(), nullable=True))
    op.create_unique_constraint('uq_orders_user_id_idempotency_key', 'orders', ['user_id', 'idempotency_key'])


def downgrade() -> None:
    op.drop_constraint('uq_orders_user_id_idempotency_key', 'orders', type_='unique')
    op.drop_column('orders', 'idempotency_key')
