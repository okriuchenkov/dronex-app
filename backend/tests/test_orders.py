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
from helpers import assert_never_oversold, delivery_only_order, fill_cart, new_order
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
    body = {"address": WORTH}
    assert (await post(client, "/api/orders", body)).status_code == 401
    assert (await post(client, "/api/orders/quote", body)).status_code == 401


async def test_blank_address_label_is_rejected(client):
    await signed_in(client)
    r = await post(client, "/api/orders", {"address": {**WORTH, "label": "   "}})
    assert r.status_code == 422


async def test_shops_and_suggest(client):
    await signed_in(client)
    shops = (await client.get("/api/shops")).json()
    assert len(shops) == 8 and set(shops[0]) == {"id", "name", "category", "address"}
    r = (await client.get("/api/addresses/suggest", params={"q": "worth"})).json()
    assert [a["label"] for a in r] == ["34 Worth St, New York"]
    assert len((await client.get("/api/addresses/suggest", params={"q": "new york"})).json()) == 5


async def test_quote_equals_create_and_ignores_client_price(client):
    await signed_in(client)
    [stock_id] = await fill_cart(client)
    body = {"address": WORTH}
    q = (await post(client, "/api/orders/quote", body)).json()
    r = await post(client, "/api/orders", {**body, "amount": 0.01, "taxes": 0, "status": "delivered",
                                           "paidAt": "2020-01-01T00:00:00Z", "durationS": 1, "route": [], "goods": 0.01,
                                           "lines": [{"stockId": stock_id, "quantity": 9, "unitPrice": 0.01}]})
    o = r.json()
    assert r.status_code == 201 and (o["goods"], o["amount"], o["taxes"]) == (q["goods"], q["amount"], q["taxes"])
    assert q["goods"] > 0 and q["total"] == round(q["goods"] + q["amount"] + q["taxes"], 2) and q["etaMinutes"] >= 1
    assert [(ln["stockId"], ln["quantity"], ln["unitPrice"]) for ln in o["lines"]] == [(stock_id, 1, o["goods"])]  # not the forged line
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
    await fill_cart(client)
    for url in ("/api/orders/quote", "/api/orders"):
        r = await post(client, url, {"address": OUTSIDE})
        assert r.status_code == 422 and r.json() == {"message": "We don't deliver there yet", "field": "address", "code": None}
    for shop in (shop_id, "00000000-0000-0000-0000-000000000000", "nope"):  # the address change's shape: delivery only
        r = await post(client, "/api/orders/quote", {"shopId": shop, "address": OUTSIDE if shop == shop_id else WORTH})
        assert r.status_code == 422 and r.json()["field"] == ("address" if shop == shop_id else "shopId")


async def test_an_order_takes_no_shop_id(client):
    """An order is made from the cart: a body with shopId is refused, not dropped; nothing is created."""
    await signed_in(client)
    await fill_cart(client)
    before = await count_orders()
    for body in ({"shopId": await a_shop()}, {"shopId": "nope"}, {"shopId": ""}, {"shop_id": await a_shop()}):
        r = await post(client, "/api/orders", {**body, "address": WORTH})
        assert r.status_code == 422 and r.json()["field"] == "shopId", (body, r.text)
    assert await count_orders() == before
    assert (await post(client, "/api/orders", {"address": WORTH})).status_code == 201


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

def confirm(client, key, address=WORTH):
    """Confirm again: the checkout of the cart (already empty after the first answer) with the same key."""
    return client.post("/api/orders", content=json.dumps({"address": address}),
                       headers={"content-type": "application/json", **({"idempotency-key": key} if key else {})})


async def count_orders():
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(Order))


async def test_same_key_gives_the_same_order(client):
    await signed_in(client)
    key, before = str(uuid.uuid4()), await count_orders()
    first = await new_order(client, key=key)
    second = await confirm(client, key)  # the answer was lost: Confirm again, the cart is empty now
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json() and await count_orders() == before + 1


async def test_parallel_same_key_gives_one_order(client):
    await signed_in(client)
    key, before = str(uuid.uuid4()), await count_orders()
    await fill_cart(client)
    rs = await asyncio.gather(*[confirm(client, key) for _ in range(4)])
    assert {r.status_code for r in rs} == {201} and len({r.json()["id"] for r in rs}) == 1
    async with session_factory() as db:
        await assert_never_oversold(db)
    assert await count_orders() == before + 1


async def test_same_key_other_details_is_409(client):
    await signed_in(client)
    key, before = str(uuid.uuid4()), await count_orders()
    assert (await new_order(client, key=key)).status_code == 201
    r = await confirm(client, key, {**WORTH, "lng": -74.0, "lat": 40.71, "label": "Elsewhere"})
    assert (r.status_code, r.json()["message"]) == (409, "This order was already created with other details")
    assert await count_orders() == before + 1


async def test_same_key_of_another_user_is_their_own_order(client):
    await signed_in(client)
    key, before = str(uuid.uuid4()), await count_orders()
    mine = await new_order(client, key=key)
    assert (await post(client, "/api/auth/logout", {})).status_code in (200, 204)
    assert (await register(client, email="other@gmail.com")).status_code in (200, 201)
    theirs = await new_order(client, key=key)
    assert theirs.status_code == 201 and theirs.json()["id"] != mine.json()["id"]
    assert await count_orders() == before + 2


async def test_without_key_orders_are_separate_and_a_bad_key_is_422(client):
    await signed_in(client)
    before = await count_orders()
    assert [(await new_order(client)).status_code for _ in range(2)] == [201, 201]
    assert await count_orders() == before + 2
    assert (await new_order(client, key="not-a-uuid")).status_code == 422


async def test_migration_0012_up_and_down_with_orders(client):
    await signed_in(client)
    before = await count_orders()
    await new_order(client, key=str(uuid.uuid4()))
    await engine.dispose()
    for step, to in (("downgrade", "0011"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    assert await count_orders() == before + 1
    assert (await new_order(client, key=str(uuid.uuid4()))).status_code == 201


# --- Change the address of an unpaid order ---

BATTERY = {"label": "1 Battery Park Plaza, New York", "lng": -74.0140, "lat": 40.7040}


def patch_address(client, order_id, address, version):
    return client.patch(f"/api/orders/{order_id}/address", content=json.dumps({"address": address, "version": version}),
                        headers={"content-type": "application/json"})


async def unpaid(client):
    await signed_in(client)
    o = (await new_order(client)).json()
    assert o["version"] == 1
    return o, o["shopId"]


async def order_row(order_id):
    async with session_factory() as s:
        return await s.get(Order, uuid.UUID(order_id))


async def test_change_address_prices_like_a_fresh_order(client):
    o, shop = await unpaid(client)
    r = await patch_address(client, o["id"], BATTERY, 1)
    assert r.status_code == 200, r.text
    changed = r.json()
    fresh = (await new_order(client, address=BATTERY)).json()
    assert changed["version"] == 2 and changed["address"] == BATTERY["label"] and changed["id"] == o["id"]
    assert (changed["amount"], changed["taxes"]) == (fresh["amount"], fresh["taxes"])
    a, b = await order_row(o["id"]), await order_row(fresh["id"])
    assert (a.lng, a.lat, a.route, a.duration_s) == (b.lng, b.lat, b.route, b.duration_s)
    assert (await client.get(f"/api/orders/{o['id']}")).json()["version"] == 2
    q = (await client.post("/api/orders/quote", json={"shopId": shop, "address": BATTERY})).json()
    assert changed["etaMinutes"] == q["etaMinutes"]  # "Now" and "New" in the sheet use the same rounding


async def test_same_address_changes_nothing(client):
    o, _ = await unpaid(client)
    r = await patch_address(client, o["id"], WORTH, 1)
    assert r.status_code == 200 and r.json() == o


async def test_change_address_outside_area_is_422_and_unchanged(client):
    o, _ = await unpaid(client)
    before = await order_row(o["id"])
    r = await patch_address(client, o["id"], OUTSIDE, 1)
    assert r.status_code == 422 and r.json() == {"message": "We don't deliver there yet", "field": "address", "code": None}
    after = await order_row(o["id"])
    assert (after.address, after.lng, after.amount, after.route, after.version) == (
        before.address, before.lng, before.amount, before.route, 1)
    assert (await patch_address(client, o["id"], {**BATTERY, "label": " "}, 1)).status_code == 422


async def test_change_address_stale_version_is_order_changed(client):
    o, _ = await unpaid(client)
    assert (await patch_address(client, o["id"], BATTERY, 1)).status_code == 200
    r = await patch_address(client, o["id"], WORTH, 1)
    assert r.status_code == 409 and r.json()["code"] == "order_changed"
    assert (await order_row(o["id"])).address == BATTERY["label"]


async def test_change_address_only_while_unpaid(client):
    o, _ = await unpaid(client)
    expected = {"pending": "This order is being paid"} | dict.fromkeys(
        ("paid", "cancelling", "cancelled"), "Only an unpaid order can change its address")
    for status, message in expected.items():
        async with session_factory() as s:
            (await s.get(Order, uuid.UUID(o["id"]))).payment_status = status
            await s.commit()
        r = await patch_address(client, o["id"], BATTERY, 1)
        assert r.status_code == 409 and r.json()["message"] == message, status
        row = await order_row(o["id"])
        assert (row.address, row.version) == (WORTH["label"], 1), status


async def test_parallel_changes_with_one_version_one_wins(client):
    o, _ = await unpaid(client)
    others = [{**BATTERY, "label": f"{BATTERY['label']} #{i}"} for i in range(4)]
    rs = await asyncio.gather(*[patch_address(client, o["id"], a, 1) for a in others])
    assert sorted(r.status_code for r in rs) == [200, 409, 409, 409]
    assert {r.json()["code"] for r in rs if r.status_code == 409} == {"order_changed"}
    won = next(r.json() for r in rs if r.status_code == 200)
    row = await order_row(o["id"])
    assert (row.address, row.version) == (won["address"], 2)


async def test_change_address_of_foreign_or_missing_order_is_404(client):
    o, _ = await unpaid(client)
    client.cookies.clear()
    await post(client, "/api/auth/register", {"name": "Bob", "email": "bob@x.io", "password": "bob-pass-123"})
    for oid in (o["id"], "00000000-0000-0000-0000-000000000000", "garbage"):
        r = await patch_address(client, oid, BATTERY, 1)
        assert r.status_code == 404 and r.json() == {"message": "Order not found", "field": None, "code": None}, oid
    assert (await order_row(o["id"])).address == WORTH["label"]


async def test_migration_0013_up_and_down_with_orders(client):
    o, shop = await unpaid(client)
    assert (await patch_address(client, o["id"], BATTERY, 1)).status_code == 200
    await engine.dispose()
    for step, to in (("downgrade", "0012"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    assert (await order_row(o["id"])).version == 1  # the column came back with its default
    assert (await new_order(client)).json()["version"] == 1


async def test_double_submitted_save_is_harmless(client):
    o, _ = await unpaid(client)
    first = await patch_address(client, o["id"], BATTERY, 1)
    second = await patch_address(client, o["id"], BATTERY, 1)  # the same Save again, with the version it saw
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()["version"] == second.json()["version"] == 2
    assert first.json()["amount"] == second.json()["amount"]
    assert (await order_row(o["id"])).version == 2


async def test_quote_keeps_the_delivery_only_shape_for_the_address_change(client):
    """{shopId, address} quotes delivery only (the cart is not read); an old order without lines still reads as one."""
    await signed_in(client)
    q = (await post(client, "/api/orders/quote", {"shopId": await a_shop(), "address": WORTH})).json()
    assert q["goods"] == 0 and q["total"] == round(q["amount"] + q["taxes"], 2)
    o = (await client.get(f"/api/orders/{await delivery_only_order()}")).json()
    assert (o["goods"], o["lines"], o["heldUntil"]) == (0, [], None)
