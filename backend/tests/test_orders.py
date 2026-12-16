from sqlalchemy import select

from app.db import session_factory
from app.models import Order, Shop, User
from app.seed import DEMO_EMAIL, seed

from test_auth import post

DEMO_PASS = "demo-pass-1"
WORTH = {"label": "34 Worth St, New York", "lng": -74.0066, "lat": 40.7178}
OUTSIDE = {"label": "Brooklyn", "lng": -73.95, "lat": 40.65}


async def signed_in(client, email=DEMO_EMAIL):
    await seed(DEMO_PASS)
    r = await post(client, "/api/auth/login", {"email": email, "password": DEMO_PASS})
    assert r.status_code == 200
    return client


async def a_shop():
    async with session_factory() as s:
        return str((await s.scalars(select(Shop).where(Shop.name == "DXL"))).one().id)


async def test_requires_login(client):
    for r in (await client.get("/api/shops"), await client.get("/api/orders"), await client.get("/api/addresses/suggest")):
        assert r.status_code == 401


async def test_create_and_quote_require_login(client):
    body = {"shopId": "x", "address": WORTH}
    assert (await post(client, "/api/orders", body)).status_code == 401
    assert (await post(client, "/api/orders/quote", body)).status_code == 401


async def test_blank_address_label_is_rejected(client):
    await signed_in(client)
    r = await post(client, "/api/orders", {"shopId": await a_shop(), "address": {**WORTH, "label": "   "}})
    assert r.status_code == 422


async def test_shops_and_suggest(client):
    await signed_in(client)
    shops = (await client.get("/api/shops")).json()
    assert len(shops) == 6 and set(shops[0]) == {"id", "name", "category", "address"}
    r = (await client.get("/api/addresses/suggest", params={"q": "worth"})).json()
    assert [a["label"] for a in r] == ["34 Worth St, New York"]
    assert len((await client.get("/api/addresses/suggest", params={"q": "new york"})).json()) == 5


async def test_quote_equals_create_and_ignores_client_price(client):
    await signed_in(client)
    shop_id = await a_shop()
    body = {"shopId": shop_id, "address": WORTH}
    q = (await post(client, "/api/orders/quote", body)).json()
    r = await post(client, "/api/orders", {**body, "amount": 0.01, "taxes": 0, "status": "delivered",
                                           "paidAt": "2020-01-01T00:00:00Z", "durationS": 1, "route": []})
    o = r.json()
    assert r.status_code == 201 and (o["amount"], o["taxes"]) == (q["amount"], q["taxes"])
    assert q["total"] == round(q["amount"] + q["taxes"], 2) and q["etaMinutes"] >= 1
    assert o["status"] == "awaiting_payment" and o["paidAt"] is None and o["eta"] is None
    assert o["shop"] == "DXL" and o["category"] == "clothes" and o["address"] == WORTH["label"]
    import re
    assert re.fullmatch(r"DX\d{9}[A-Z]{2}", o["trackingNumber"])
    async with session_factory() as s:
        row = (await s.scalars(select(Order).where(Order.tracking_number == o["trackingNumber"]))).one()
        assert row.paid_at is None and row.duration_s > 1 and len(row.route) > 2


async def test_out_of_zone_and_unknown_shop(client):
    await signed_in(client)
    shop_id = await a_shop()
    for url in ("/api/orders/quote", "/api/orders"):
        r = await post(client, url, {"shopId": shop_id, "address": OUTSIDE})
        assert r.status_code == 422 and r.json() == {"message": "We don't deliver there yet", "field": "address", "code": None}
        r = await post(client, url, {"shopId": "00000000-0000-0000-0000-000000000000", "address": WORTH})
        assert r.status_code == 422 and r.json()["field"] == "shopId"
        r = await post(client, url, {"shopId": "nope", "address": WORTH})
        assert r.status_code == 422 and r.json()["field"] == "shopId"


async def test_list_and_status_filter(client):
    await signed_in(client)
    assert len((await client.get("/api/orders")).json()) == 24
    assert len((await client.get("/api/orders", params={"status": "in_progress"})).json()) == 2
    assert len((await client.get("/api/orders", params={"status": "awaiting_payment"})).json()) == 1
    assert (await client.get("/api/orders", params={"status": "bogus"})).status_code == 422
    ids = [o["id"] for o in (await client.get("/api/orders")).json()]
    assert (await client.get(f"/api/orders/{ids[0]}")).status_code == 200


async def test_foreign_or_missing_order_is_404(client):
    await signed_in(client)
    async with session_factory() as s:
        demo = (await s.scalars(select(User).where(User.email == DEMO_EMAIL))).one()
        mine = (await s.scalars(select(Order).where(Order.user_id == demo.id))).first()
    client.cookies.clear()
    await post(client, "/api/auth/register", {"name": "Bob", "email": "bob@x.io", "password": "bob-pass-123"})
    assert (await client.get("/api/orders")).json() == []
    for oid in (str(mine.id), "00000000-0000-0000-0000-000000000000", "garbage"):
        r = await client.get(f"/api/orders/{oid}")
        assert r.status_code == 404 and r.json() == {"message": "Order not found", "field": None, "code": None}
