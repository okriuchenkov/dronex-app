from datetime import timedelta

from app import clock as c
from helpers import add_orders
from test_orders import signed_in


async def test_demo_seed_has_exactly_one_unread(client):
    await signed_in(client)
    assert (await client.get("/api/notices/unread-count")).json() == {"count": 1}
    ns = (await client.get("/api/notices")).json()
    assert len(ns) == 3 and [n["read"] for n in ns].count(False) == 1 and ns[0]["read"] is False
    assert ns[0]["title"] == "Your Shipping Delivered" and ns[0]["body"].startswith("Order ")
    assert ns[0]["id"] == ns[0]["orderId"]


async def test_notice_appears_on_delivery_and_read_and_clear(client, clock):
    await signed_in(client)
    now = c.now()
    clock.set(now)
    await client.post("/api/notices/clear")
    assert (await client.get("/api/notices")).json() == []
    await add_orders(1, start=now, tag="FRESH")
    assert (await client.get("/api/notices")).json() == []  # still flying
    clock.advance(60)
    ns = (await client.get("/api/notices")).json()
    assert [n["body"] for n in ns] == ["Order FRESH0000"] and ns[0]["read"] is False
    assert (await client.get("/api/notices/unread-count")).json() == {"count": 1}
    assert (await client.post("/api/notices/read")).status_code == 204
    assert (await client.get("/api/notices/unread-count")).json() == {"count": 0}
    assert (await client.get("/api/notices")).json()[0]["read"] is True
    await add_orders(1, start=now + timedelta(seconds=30), tag="LATER")
    clock.advance(60)
    assert (await client.get("/api/notices/unread-count")).json() == {"count": 1}
    assert (await client.post("/api/notices/clear")).status_code == 204
    assert (await client.get("/api/notices")).json() == []


async def test_requires_login(client):
    for r in (await client.get("/api/notices"), await client.get("/api/notices/unread-count"),
              await client.post("/api/notices/read"), await client.post("/api/notices/clear")):
        assert r.status_code == 401
