"""payments.page_url: mono's payment page of an invoice, given back on a repeated Pay

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'


def upgrade() -> None:
    op.add_column('payments', sa.Column('page_url', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('payments', 'page_url')
