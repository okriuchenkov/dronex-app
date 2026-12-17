import asyncio
import json
import subprocess
import sys
import uuid

from sqlalchemy import func, select

from app.db import engine, session_factory
from app.models import Order, Shop, User
from app.seed import DEMO_EMAIL, seed

from conftest import BACKEND
from test_auth import post, register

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


# --- Idempotency-Key: one order per checkout ---

async def create_with(client, key, shop, address=WORTH):
    return await client.post("/api/orders", content=json.dumps({"shopId": shop, "address": address}),
                             headers={"content-type": "application/json", **({"idempotency-key": key} if key else {})})


async def count_orders():
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(Order))


async def test_same_key_gives_the_same_order(client):
    await signed_in(client)
    shop, key, before = await a_shop(), str(uuid.uuid4()), await count_orders()
    first, second = await create_with(client, key, shop), await create_with(client, key, shop)
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json() and await count_orders() == before + 1


async def test_parallel_same_key_gives_one_order(client):
    await signed_in(client)
    shop, key, before = await a_shop(), str(uuid.uuid4()), await count_orders()
    rs = await asyncio.gather(*[create_with(client, key, shop) for _ in range(4)])
    assert {r.status_code for r in rs} == {201} and len({r.json()["id"] for r in rs}) == 1
    assert await count_orders() == before + 1


async def test_same_key_other_details_is_409(client):
    await signed_in(client)
    shop, key, before = await a_shop(), str(uuid.uuid4()), await count_orders()
    assert (await create_with(client, key, shop)).status_code == 201
    r = await create_with(client, key, shop, {**WORTH, "lng": -74.0, "lat": 40.71, "label": "Elsewhere"})
    assert (r.status_code, r.json()["message"]) == (409, "This order was already created with other details")
    assert await count_orders() == before + 1


async def test_same_key_of_another_user_is_their_own_order(client):
    await signed_in(client)
    shop, key, before = await a_shop(), str(uuid.uuid4()), await count_orders()
    mine = await create_with(client, key, shop)
    assert (await post(client, "/api/auth/logout", {})).status_code in (200, 204)
    assert (await register(client, email="other@gmail.com")).status_code in (200, 201)
    theirs = await create_with(client, key, shop)
    assert theirs.status_code == 201 and theirs.json()["id"] != mine.json()["id"]
    assert await count_orders() == before + 2


async def test_without_key_orders_are_separate_and_a_bad_key_is_422(client):
    await signed_in(client)
    shop, before = await a_shop(), await count_orders()
    assert [(await create_with(client, None, shop)).status_code for _ in range(2)] == [201, 201]
    assert await count_orders() == before + 2
    assert (await create_with(client, "not-a-uuid", shop)).status_code == 422


async def test_migration_0012_up_and_down_with_orders(client):
    await signed_in(client)
    shop, before = await a_shop(), await count_orders()
    await create_with(client, str(uuid.uuid4()), shop)
    await engine.dispose()
    for step, to in (("downgrade", "0011"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    assert await count_orders() == before + 1
    assert (await create_with(client, str(uuid.uuid4()), shop)).status_code == 201
