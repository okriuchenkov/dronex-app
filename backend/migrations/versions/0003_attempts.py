"""attempts

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'


def upgrade() -> None:
    op.create_table('attempts',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('kind', sa.String(), nullable=False),
    sa.Column('key_hash', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_attempts_kind_key_hash_created_at', 'attempts', ['kind', 'key_hash', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_attempts_kind_key_hash_created_at', table_name='attempts')
    op.drop_table('attempts')
