"""assistant_actions: what the assistant proposed and the button confirms (app/assistant_actions.py)

Revision ID: 0016
Revises: 0015
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0016'
down_revision = '0015'


def upgrade() -> None:
    # The LangGraph checkpoint tables are not here: the checkpointer creates its own (assistant_actions.setup, at the API start).
    op.create_table(
        'assistant_actions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('payload', postgresql.JSONB(), nullable=False),
        sa.Column('card', postgresql.JSONB(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('result', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind in ('change_address','cancel')"),
        sa.CheckConstraint("status in ('pending','running','done','declined','expired','failed')"),
    )
    op.create_index('ix_assistant_actions_user_id', 'assistant_actions', ['user_id'])


def downgrade() -> None:
    op.drop_table('assistant_actions')
