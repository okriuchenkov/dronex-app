from datetime import timedelta

from app import clock as c
from helpers import add_orders
from test_auth import post
from test_orders import WORTH, a_shop, signed_in


async def test_tracking_stages_and_errors(client, clock):
    await signed_in(client)
    now = c.now()
    clock.set(now)
    (oid,) = await add_orders(1, start=now, duration_s=1000)
    t = (await client.get(f"/api/orders/{oid}/tracking")).json()
    assert set(t) == {"orderId", "route", "paidAt", "durationS", "stage", "stages", "eta"}
    assert t["orderId"] == oid and t["durationS"] == 1000 and t["stage"] == "accepted" and len(t["route"]) == 2
    clock.advance(1000)
    t = (await client.get(f"/api/orders/{oid}/tracking")).json()
    assert t["stage"] == "delivered" and [s["stage"] for s in t["stages"]][-1] == "delivered"

    o = (await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})).json()
    r = await client.get(f"/api/orders/{o['id']}/tracking")
    assert r.status_code == 409 and r.json()["message"] == "Order is not paid yet"


async def test_someone_elses_order_is_404(client):
    await signed_in(client)
    r = await post(client, "/api/auth/register", {"name": "Eve", "email": "eve@gmail.com", "password": "password-1"})
    assert r.status_code in (200, 201)
    (oid,) = await add_orders(1, start=c.now() - timedelta(hours=1))  # demo's order, Eve is signed in now
    r = await client.get(f"/api/orders/{oid}/tracking")
    assert r.status_code == 404 and r.json()["message"] == "Order not found"
    assert (await client.get("/api/orders/not-a-uuid/tracking")).status_code == 404
