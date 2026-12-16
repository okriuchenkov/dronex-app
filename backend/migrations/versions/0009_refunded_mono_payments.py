"""mono payments whose refund succeeded are reversed (#148: before the fix a later in-between webhook left them pending)

Revision ID: 0009
Revises: 0008
"""
from alembic import op

revision = '0009'
down_revision = '0008'


def upgrade() -> None:
    op.execute("UPDATE payments p SET status = 'reversed' WHERE p.provider = 'mono' AND p.kind = 'payment' "
               "AND p.status NOT IN ('failure', 'expired', 'reversed') AND EXISTS (SELECT 1 FROM payments r "
               "WHERE r.order_id = p.order_id AND r.provider = 'mono' AND r.kind = 'refund' AND r.status = 'success')")


def downgrade() -> None:
    # Nothing to undo: "reversed" is a status mono itself sends and 0008's code reads it; the old in-between
    # statuses were wrong and are not kept.
    pass
