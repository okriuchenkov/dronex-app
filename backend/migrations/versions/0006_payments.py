"""payments: transactions (payments and refunds) of orders

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'


def upgrade() -> None:
    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('order_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('amount_usd', sa.Numeric(10, 2), nullable=False),
        sa.Column('amount_uah_kop', sa.Integer(), nullable=True),
        sa.Column('invoice_id', sa.String(), nullable=True, unique=True),
        sa.Column('card_last4', sa.String(4), nullable=True),
        sa.Column('provider_modified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("provider in ('mono','demo_card','demo_seed')", name='payments_provider_check'),
        sa.CheckConstraint("kind in ('payment','refund')", name='payments_kind_check'),
    )
    op.create_index('ix_payments_order_id', 'payments', ['order_id'])
    op.create_index('ix_payments_user_id', 'payments', ['user_id'])


def downgrade() -> None:
    # 0005's downgrade drops payment_status, and an order with paid_at then counts as paid (and soon delivered):
    # cancelled orders go back to unpaid first. Their promo stays redeemed, as it was on cancel.
    op.execute("UPDATE orders SET payment_status = 'unpaid', paid_at = NULL, departs_at = NULL, delay_s = 0, "
               "events = '[]'::jsonb WHERE payment_status IN ('cancelling', 'cancelled')")
    op.drop_table('payments')
