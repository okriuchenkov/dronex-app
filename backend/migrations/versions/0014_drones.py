"""drones and orders.drone_id: a fixed drone and takeoff time at payment (app/fleet.py)

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'


def upgrade() -> None:
    op.create_table(
        'drones',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('code', sa.String(), nullable=False),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=True),
        sa.Column('unavailable_until', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('user_id', 'code', name='drones_user_id_code_key', postgresql_nulls_not_distinct=True),
    )
    # Orders paid before keep flying without a drone; the shared fleet comes from `python -m app.seed --catalog`.
    op.add_column('orders', sa.Column('drone_id', sa.UUID(), nullable=True))
    op.create_foreign_key('orders_drone_id_fkey', 'orders', 'drones', ['drone_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_orders_drone_id', 'orders', ['drone_id'])


def downgrade() -> None:
    op.drop_index('ix_orders_drone_id', 'orders')
    op.drop_column('orders', 'drone_id')
    op.drop_table('drones')
