"""realtime tickets: one-time passes for the WebSocket

Revision ID: 0007
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0005'  # 0006_payments (#134) is in flight: re-point to '0006' once it lands


def upgrade() -> None:
    op.create_table('realtime_tickets',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('session_id', sa.UUID(), nullable=False),
    sa.Column('token_hash', sa.String(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['session_id'], ['auth_sessions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_realtime_tickets_user_id'), 'realtime_tickets', ['user_id'], unique=False)
    op.create_index(op.f('ix_realtime_tickets_session_id'), 'realtime_tickets', ['session_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_realtime_tickets_session_id'), table_name='realtime_tickets')
    op.drop_index(op.f('ix_realtime_tickets_user_id'), table_name='realtime_tickets')
    op.drop_table('realtime_tickets')
