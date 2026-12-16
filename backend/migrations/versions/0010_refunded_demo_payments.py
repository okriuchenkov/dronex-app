"""demo payments whose refund succeeded are reversed (#152: before the fix a cancelled demo payment stayed success)

Revision ID: 0010
Revises: 0009
"""
from alembic import op

revision = '0010'
down_revision = '0009'


def upgrade() -> None:
    op.execute("UPDATE payments p SET status = 'reversed' WHERE p.provider IN ('demo_card', 'demo_seed') "
               "AND p.kind = 'payment' AND p.status = 'success' AND EXISTS (SELECT 1 FROM payments r "
               "WHERE r.order_id = p.order_id AND r.provider = p.provider AND r.kind = 'refund' AND r.status = 'success')")


def downgrade() -> None:
    # Nothing to undo: "reversed" is a status 0008's code already reads (shown as "Refunded"); the old "success" of a
    # refunded payment was wrong and is not kept.
    pass
