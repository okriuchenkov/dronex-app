"""rule_chunks: the delivery rules by section, with an embedding and a full text column (app/rules)

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = '0015'
down_revision = '0014'


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    # About 12 rows: both searches scan the table, so there is no vector or GIN index.
    op.create_table(
        'rule_chunks',
        sa.Column('heading', sa.String(), primary_key=True),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('text_hash', sa.String(), nullable=False),
        sa.Column('model', sa.String(), nullable=True),
        sa.Column('embedding', Vector(768), nullable=True),
        sa.Column('tsv', TSVECTOR(), sa.Computed("to_tsvector('english', heading || ' ' || text)", persisted=True)),
    )


def downgrade() -> None:
    op.drop_table('rule_chunks')  # the extension stays: dropping it is not this table's business
