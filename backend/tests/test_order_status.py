import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import select

from app import clock as c
from app import flight, orders
from app.db import session_factory
from app.models import Order
from test_auth import post
from test_orders import WORTH, a_shop, signed_in

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def order(payment_status="paid"):
    o = SimpleNamespace(id=uuid.uuid4(), route=[[0, 0], [1, 1]], duration_s=1000)
    flight.start(o, T0)
    o.payment_status, o.events, o.delay_s = payment_status, [], 0
    return o


def test_status_from_payment_and_clock():
    dep = T0 + timedelta(seconds=flight.HOLD_S)
    assert orders.status(order(), T0 + timedelta(seconds=1)) == "in_progress"  # accepted, waiting to leave
    assert orders.status(order(), dep + timedelta(seconds=999)) == "in_progress"
    assert orders.status(order(), dep + timedelta(seconds=1000)) == "delivered"
    for paid, shown in [("unpaid", "awaiting_payment"), ("pending", "payment_pending"), ("cancelling", "cancelling"),
                        ("cancelled", "cancelled")]:
        assert orders.status(order(paid), dep + timedelta(days=1)) == shown
        assert orders.eta(order(paid), T0) is None


async def test_api_status_follows_clock(client, clock):
    await signed_in(client)
    r = await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})
    oid = r.json()["id"]
    assert r.json()["status"] == "awaiting_payment"
    now = c.now()
    async with session_factory() as s:  # mark it paid directly, without its drawn events
        o = (await s.scalars(select(Order).where(Order.id == oid))).one()
        flight.start(o, now)
        o.events, o.delay_s, dur = [], 0, o.duration_s
        await s.commit()
    clock.set(now + timedelta(seconds=1))
    o = (await client.get(f"/api/orders/{oid}")).json()
    assert o["status"] == "in_progress" and o["eta"] is not None
    clock.set(now + timedelta(seconds=flight.HOLD_S + dur - 1))
    assert (await client.get(f"/api/orders/{oid}")).json()["status"] == "in_progress"
    clock.set(now + timedelta(seconds=flight.HOLD_S + dur))
    assert (await client.get(f"/api/orders/{oid}")).json()["status"] == "delivered"
