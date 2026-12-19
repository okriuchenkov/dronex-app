"""assistant_messages.sources and .action_id: the rules an answer used, the card it proposed (M6)

Revision ID: 0017
Revises: 0016
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0017'
down_revision = '0016'


def upgrade() -> None:
    op.add_column('assistant_messages', sa.Column('sources', postgresql.JSONB(), nullable=True))
    op.add_column('assistant_messages', sa.Column(
        'action_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('assistant_actions.id', ondelete='SET NULL'),
        nullable=True))


def downgrade() -> None:
    op.drop_column('assistant_messages', 'action_id')
    op.drop_column('assistant_messages', 'sources')
