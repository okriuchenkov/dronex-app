"""The local MCP server, driven by the SDK's client against the data of a demo account."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp.client import Client
from sqlalchemy import text

from app import mcp_server
from app.db import session_factory
from test_assistant_tools import actions, index_rules, own_orders, snapshot
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: autouse fixture)

NAMES = {"list_orders", "get_order_tracking", "get_order_payments", "list_promos", "cancellation_status",
         "search_rules"}


def data(result) -> dict:
    return json.loads(result.content[0].text)


async def server_for(email):
    return mcp_server.build_server(await mcp_server.user_id(email))


async def test_lists_read_only_tools_and_reads_an_order(client):
    me = await demo(client)
    async with Client(await server_for(me["email"])) as c:
        listed = (await c.list_tools()).tools
        assert {t.name for t in listed} == NAMES  # no propose_*, no find_address
        for t in listed:
            assert "user" not in " ".join(t.input_schema.get("properties", {})).lower()  # no tool takes a user
            assert "propose" not in (t.description or "")
        mine = {o.tracking_number for o in await own_orders(me["email"])}
        orders = data(await c.call_tool("list_orders", {}))["orders"]
        assert orders and {o["trackingNumber"] for o in orders} <= mine
        one = data(await c.call_tool("get_order_tracking", {"order": orders[0]["trackingNumber"]}))
        assert one["trackingNumber"] == orders[0]["trackingNumber"]


async def test_another_users_order_is_not_found(client):
    me = await demo(client)
    async with from_ip("10.9.0.2") as other:
        theirs = (await own_orders((await demo(other))["email"]))[0].tracking_number
    async with Client(await server_for(me["email"])) as c:
        res = await c.call_tool("get_order_tracking", {"order": theirs})
        assert data(res) == {"error": "Order not found among the user's orders. Do not look it up again: tell the user."}


async def test_no_tool_writes(client):
    me = await demo(client)
    await index_rules()
    before = await snapshot()
    async with Client(await server_for(me["email"])) as c:
        orders = data(await c.call_tool("list_orders", {}))["orders"]
        await c.call_tool("list_promos", {})
        await c.call_tool("search_rules", {"question": "refund"})
        for name in ("get_order_tracking", "get_order_payments", "cancellation_status"):
            await c.call_tool(name, {"order": orders[0]["trackingNumber"]})
    assert await snapshot() == before and await actions() == []


def test_unknown_email_stops_the_server():
    env = {**os.environ, "DRONEX_MCP_USER": "nobody@example.com"}
    r = subprocess.run([sys.executable, "-m", "app.mcp_server"], env=env, capture_output=True, text=True,
                       cwd=Path(__file__).parent.parent, timeout=60)
    assert r.returncode == 1 and "DRONEX_MCP_USER must be the e-mail of an existing user" in r.stderr


async def test_the_transaction_refuses_a_write(client):
    async def sneaky(ctx):
        await ctx.deps.db.execute(text("UPDATE users SET name = name"))

    with pytest.raises(Exception, match="read-only"):
        await mcp_server._wrap(sneaky, None)()
