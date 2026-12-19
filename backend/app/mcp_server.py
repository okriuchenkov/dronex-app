"""MCP server for a developer's computer (dev dependency `mcp`, never in the production image): Claude Desktop or
Claude Code ask about the orders of one local user, read-only, over stdio (no port). Run: `python -m app.mcp_server`.
The user is the e-mail in DRONEX_MCP_USER; no tool takes a user. The proposals are not offered: no button outside the
chat. Every tool but `search_rules` runs in a read-only transaction; `search_rules` opens its own session and only
SELECTs from the rules table. Details: docs/mcp.md."""
import asyncio
import inspect
import os
import re
import sys
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from mcp.server import MCPServer
from sqlalchemy import select, text

from app import assistant_tools as tools
from app import clock
from app.assistant import Deps
from app.db import session_factory
from app.models import User

OFFERED = (tools.list_orders, tools.get_order_tracking, tools.get_order_payments, tools.list_promos,
           tools.cancellation_status, tools.search_rules)  # find_address only serves the proposals
# the model's docstring points to a proposal tool that is not offered here
PROPOSAL = re.compile(r" To cancel, use propose_cancel.*?button\.", re.S)


def _wrap(fn, user_id):
    async def call(**args):
        async with session_factory() as db:
            await db.execute(text("SET TRANSACTION READ ONLY"))
            return await fn(SimpleNamespace(deps=Deps(db=db, user_id=user_id, now=clock.now(), tz=ZoneInfo("UTC"))),
                            **args)

    params = list(inspect.signature(fn).parameters.values())[1:]  # without ctx
    call.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    call.__annotations__ = {p.name: p.annotation for p in params}
    return call


def build_server(user_id) -> MCPServer:
    server = MCPServer("dronex")
    for fn in OFFERED:
        server.add_tool(_wrap(fn, user_id), name=fn.__name__, description=PROPOSAL.sub("", inspect.getdoc(fn)))
    return server


async def user_id(email: str):
    async with session_factory() as db:
        return await db.scalar(select(User.id).where(User.email == email.strip().lower()))


def main() -> None:
    email = os.environ.get("DRONEX_MCP_USER", "")
    uid = asyncio.run(user_id(email)) if email else None
    if not uid:
        sys.exit(f"DRONEX_MCP_USER must be the e-mail of an existing user of the local database (got {email!r}).")
    build_server(uid).run()  # stdio


if __name__ == "__main__":
    main()
