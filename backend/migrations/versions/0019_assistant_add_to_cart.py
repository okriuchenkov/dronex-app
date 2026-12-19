"""assistant_actions.kind allows add_to_cart, assistant_messages.button allows cart (M6b: the assistant on the catalog)

Revision ID: 0019
Revises: 0018
"""
from alembic import op

revision = '0019'
down_revision = '0018'


def _checks(kinds: str, buttons: str) -> None:
    # Postgres named the unnamed checks of 0011 and 0016 <table>_<column>_check
    op.drop_constraint('assistant_actions_kind_check', 'assistant_actions', type_='check')
    op.create_check_constraint('assistant_actions_kind_check', 'assistant_actions', f"kind in ({kinds})")
    op.drop_constraint('assistant_messages_button_check', 'assistant_messages', type_='check')
    op.create_check_constraint('assistant_messages_button_check', 'assistant_messages', f"button in ({buttons})")


def upgrade() -> None:
    _checks("'change_address','cancel','add_to_cart'", "'live_map','order','cart'")


def downgrade() -> None:
    op.execute("DELETE FROM assistant_actions WHERE kind = 'add_to_cart'")  # their messages keep the text (SET NULL)
    op.execute("UPDATE assistant_messages SET button = NULL WHERE button = 'cart'")
    _checks("'change_address','cancel'", "'live_map','order'")
