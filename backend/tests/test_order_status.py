from datetime import timedelta
from types import SimpleNamespace

from app import orders

T0 = __import__("datetime").datetime(2026, 1, 1, tzinfo=__import__("datetime").UTC)


def order(paid):
    return SimpleNamespace(paid_at=paid, duration_s=1000)


def test_status_from_clock():
    assert orders.status(order(None), T0) == "awaiting_payment"
    assert orders.status(order(T0), T0 + timedelta(seconds=1)) == "in_progress"
    assert orders.status(order(T0), T0 + timedelta(seconds=999)) == "in_progress"
    assert orders.status(order(T0), T0 + timedelta(seconds=1000)) == "delivered"


def test_stages_appear_by_fraction():
    o = order(T0)
    names = lambda s: [x["stage"] for x in orders.stages(o, T0 + timedelta(seconds=s))]  # noqa: E731
    assert orders.stages(order(None), T0) == []
    assert names(0) == ["accepted"]
    assert names(49) == ["accepted"] and names(50) == ["accepted", "sent"]
    assert names(700) == ["accepted", "sent", "arriving"]
    assert names(1000)[-1] == "delivered" and len(names(1000)) == 4
    assert orders.stages(o, T0 + timedelta(seconds=50))[1]["at"] == T0 + timedelta(seconds=50)


async def test_api_status_follows_clock(client, clock):
    from datetime import timedelta as td
    from sqlalchemy import select
    from app import clock as c
    from app.db import session_factory
    from app.models import Order
    from test_orders import WORTH, a_shop, signed_in
    from test_auth import post

    await signed_in(client)
    r = await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})
    oid = r.json()["id"]
    assert r.json()["status"] == "awaiting_payment"
    now = c.now()
    async with session_factory() as s:  # payment itself comes with Task 7: mark it paid directly
        o = (await s.scalars(select(Order).where(Order.id == oid))).one()
        o.paid_at, dur = now, o.duration_s
        await s.commit()
    clock.set(now + td(seconds=1))
    o = (await client.get(f"/api/orders/{oid}")).json()
    assert o["status"] == "in_progress" and o["eta"] is not None
    clock.set(now + td(seconds=dur))
    assert (await client.get(f"/api/orders/{oid}")).json()["status"] == "delivered"
