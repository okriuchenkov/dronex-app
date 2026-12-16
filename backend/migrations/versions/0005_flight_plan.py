"""orders: payment_status and the flight plan (departs_at, delay_s, events)

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'


def upgrade() -> None:
    op.add_column('orders', sa.Column('payment_status', sa.String(), server_default='unpaid', nullable=False))
    op.add_column('orders', sa.Column('departs_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('delay_s', sa.Integer(), server_default='0', nullable=False))
    op.add_column('orders', sa.Column('events', postgresql.JSONB(astext_type=sa.Text()),
                                      server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.create_check_constraint('orders_payment_status_check', 'orders',
                               "payment_status in ('unpaid','pending','paid','cancelling','cancelled')")
    # Orders paid before M4 fly as they did: no hold before departure, no events.
    op.execute("UPDATE orders SET payment_status = 'paid', departs_at = paid_at WHERE paid_at IS NOT NULL")


def downgrade() -> None:
    op.drop_constraint('orders_payment_status_check', 'orders')
    for c in ('events', 'delay_s', 'departs_at', 'payment_status'):
        op.drop_column('orders', c)
