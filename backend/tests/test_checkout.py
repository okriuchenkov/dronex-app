"""M6b checkout: every line of the cart or nothing, under shelf locks; the last pack goes to one buyer only.
Parallel tests send real concurrent requests (one DB connection each) and run 20 times."""
import asyncio
import uuid
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, text, update

from app import stock
from app.db import session_factory
from app.main import app
from app.models import CartItem, Order, OrderItem, Payment, Shop, Stock
from app.seed import seed_catalog, shelf_rows
from helpers import assert_never_oversold
from test_auth import register
from test_cards import add as add_card
from test_cart import PARA10, add, rows
from test_orders import BATTERY, WORTH

RUNS = range(20)
NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)
IBU10 = ("Meds Pharmacy", "Ibuprofen 200 mg", "10 tablets")
SEAPORT20 = ("Seaport Drugstore", "Paracetamol 500 mg", "20 tablets")  # 2 left
SEAPORT10 = ("Seaport Drugstore", "Paracetamol 500 mg", "10 tablets")  # 25 left


@pytest.fixture(autouse=True)
async def seeded():
    async with session_factory() as s, s.begin():
        await seed_catalog(s)


@pytest.fixture
async def buyers():
    """make(n): n signed-in registered users, each with its own client (cookies), so requests really run in parallel."""
    async with AsyncExitStack() as stack:
        async def make(n):
            out = []
            for _ in range(n):
                c = await stack.enter_async_context(
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
                assert (await register(c, email=f"b{uuid.uuid4().hex[:8]}@x.io")).status_code == 201
                out.append(c)
            return out
        yield make


def checkout(c, key=None, address=WORTH):
    return c.post("/api/orders", json={"address": address}, headers={"idempotency-key": key} if key else {})


async def set_stock(stock_id, **values):
    async with session_factory() as s:
        await s.execute(update(Stock).where(Stock.id == uuid.UUID(stock_id)).values(**values))
        await s.commit()


async def never_oversold():
    async with session_factory() as s:
        await assert_never_oversold(s)


async def count(model, *where):
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(model).where(*where))


def refusal(*lines):
    return {"message": "Some items are no longer available", "field": None, "code": "out_of_stock",
            "lines": [dict(zip(("stockId", "product", "variant", "requested", "available"), ln)) for ln in lines]}


@pytest.mark.parametrize("run", RUNS)
async def test_last_pack_goes_to_one_buyer(buyers, run):
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=1)
    a, b = await buyers(2)
    for c in (a, b):
        assert (await add(c, para)).status_code == 200
    rs = await asyncio.gather(checkout(a), checkout(b))
    assert sorted(r.status_code for r in rs) == [201, 409], [r.text for r in rs]
    lost = next(r for r in rs if r.status_code == 409)
    assert lost.json() == refusal((para, "Paracetamol 500 mg", "10 tablets", 1, 0))
    assert await count(Order) == 1 and await count(OrderItem) == 1
    await never_oversold()


@pytest.mark.parametrize("run", RUNS)
async def test_five_buyers_three_packs(buyers, run):
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=3)
    cs = await buyers(5)
    for c in cs:
        assert (await add(c, para)).status_code == 200
    rs = await asyncio.gather(*(checkout(c) for c in cs))
    assert sorted(r.status_code for r in rs) == [201] * 3 + [409] * 2, [r.text for r in rs]
    assert await count(Order) == 3
    await never_oversold()


@pytest.mark.parametrize("run", RUNS)
async def test_opposite_order_carts_do_not_deadlock(buyers, run):
    [para], [ibu] = await rows(*PARA10), await rows(*IBU10)
    for s in (para, ibu):
        await set_stock(s, quantity=1)
    a, b = await buyers(2)
    for c, order in ((a, (para, ibu)), (b, (ibu, para))):
        for s in order:
            assert (await add(c, s)).status_code == 200
    rs = await asyncio.gather(checkout(a), checkout(b))
    assert sorted(r.status_code for r in rs) == [201, 409], [r.text for r in rs]  # a deadlock would be a 500
    lost = next(r for r in rs if r.status_code == 409).json()
    assert sorted(ln["stockId"] for ln in lost["lines"]) == sorted([para, ibu])
    await never_oversold()


async def test_checkout_takes_the_cart(client, clock):
    clock.set(NOW)
    await register(client)
    [para], [ibu] = await rows(*PARA10), await rows(*IBU10)
    await add(client, para, 2)
    await add(client, ibu, 1)
    cart = (await client.get("/api/cart")).json()
    q = (await client.post("/api/orders/quote", json={"address": WORTH})).json()
    delivery = (await client.post("/api/orders/quote", json={"shopId": cart["shop"]["id"], "address": WORTH})).json()
    assert (q["amount"], q["taxes"], q["etaMinutes"]) == (delivery["amount"], delivery["taxes"], delivery["etaMinutes"])
    assert q["goods"] == cart["goodsTotal"] and delivery["goods"] == 0
    assert q["total"] == round(q["goods"] + q["amount"] + q["taxes"], 2)
    assert (await client.get("/api/cart")).json() == cart  # the quote takes nothing
    r = await checkout(client)
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["shop"] == "Meds Pharmacy" and o["status"] == "awaiting_payment"
    assert (o["goods"], o["amount"], o["taxes"]) == (q["goods"], q["amount"], q["taxes"])
    assert datetime.fromisoformat(o["heldUntil"]) == NOW + timedelta(minutes=15)
    assert [(ln["stockId"], ln["product"], ln["variant"], ln["unitPrice"], ln["quantity"]) for ln in o["lines"]] == [
        (ibu, "Ibuprofen 200 mg", "10 tablets", next(c["unitPrice"] for c in cart["lines"] if c["stockId"] == ibu), 1),
        (para, "Paracetamol 500 mg", "10 tablets", 3.2, 2)]
    assert (await client.get("/api/cart")).json()["lines"] == []
    assert (await client.get(f"/api/orders/{o['id']}")).json() == o
    await add(client, para)
    assert (await client.get("/api/cart")).json()["lines"][0]["available"] == 12 - 2  # the order holds its goods


async def test_refusal_takes_nothing_and_keeps_the_cart(client):
    await register(client)
    [two], [plenty] = await rows(*SEAPORT20), await rows(*SEAPORT10)
    await add(client, plenty, 4)
    await add(client, two, 3)
    before = (await client.get("/api/cart")).json()
    r = await checkout(client)
    assert r.status_code == 409 and r.json() == refusal((two, "Paracetamol 500 mg", "20 tablets", 3, 2))
    assert (await client.get("/api/cart")).json() == before
    assert await count(Order) == 0 and await count(OrderItem) == 0


async def test_parallel_checkouts_with_one_key_make_one_order(client):
    await register(client)
    [para] = await rows(*PARA10)
    await add(client, para, 2)
    key = str(uuid.uuid4())
    rs = await asyncio.gather(checkout(client, key), checkout(client, key))
    assert [r.status_code for r in rs] == [201, 201] and rs[0].json()["id"] == rs[1].json()["id"]
    assert await count(Order) == 1 and await count(CartItem) == 0
    third = await checkout(client, key)  # the cart is empty now: the key still gives back its order
    assert third.status_code == 201 and third.json()["id"] == rs[0].json()["id"]
    r = await checkout(client, key, BATTERY)
    assert (r.status_code, r.json()["message"]) == (409, "This order was already created with other details")
    assert await count(Order) == 1


async def test_empty_cart_and_the_checkout_limit(client):
    await register(client)
    r = await checkout(client)
    assert (r.status_code, r.json()["code"]) == (422, "cart_empty")
    r = await client.post("/api/orders/quote", json={"address": WORTH})
    assert (r.status_code, r.json()["code"]) == (422, "cart_empty")
    for _ in range(18):  # refused checkouts count, both shapes count
        assert (await checkout(client)).status_code == 422
    shop = (await client.get("/api/shops")).json()[0]["id"]
    assert (await client.post("/api/orders", json={"shopId": shop, "address": WORTH})).status_code == 201
    r = await checkout(client)
    assert (r.status_code, r.json()["code"]) == (429, "checkout") and "Retry-After" in r.headers
    r = await client.post("/api/orders", json={"shopId": shop, "address": WORTH})
    assert (r.status_code, r.json()["code"]) == (429, "checkout")


async def test_seed_price_change_keeps_the_order_price(client, clock):
    """Review focus 1: the cart shows the seed's new price; the order keeps its checkout price and the payment charges it."""
    clock.set(NOW)
    await register(client)
    [para] = await rows(*PARA10)
    await set_stock(para, price=1)  # the price of an earlier seed; the seed below brings it back to 3.20
    await add(client, para, 2)
    o = (await checkout(client)).json()
    assert o["goods"] == 2 and o["lines"][0]["unitPrice"] == 1
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    assert (await add(client, para)).json()["lines"][0]["unitPrice"] == 3.2
    assert (await client.get(f"/api/orders/{o['id']}")).json()["lines"][0]["unitPrice"] == 1
    card = (await add_card(client))["id"]
    r = await client.post(f"/api/orders/{o['id']}/pay", json={"cardId": card})
    assert r.status_code == 200, r.text
    async with session_factory() as s:
        paid = await s.scalar(select(Payment).where(Payment.order_id == uuid.UUID(o["id"])))
    assert float(paid.amount_usd) == round(2 + o["amount"] + o["taxes"], 2)


@pytest.mark.parametrize("run", RUNS)
async def test_seed_during_checkouts_never_oversells(buyers, run):
    """Review focus 2: `seed --catalog` at a production start runs while checkouts go on; it only raises quantities."""
    lasts = [(await rows(*PARA10))[0], (await rows(*IBU10))[0], (await rows(*SEAPORT20))[0]]
    for s in lasts:
        await set_stock(s, quantity=1)
    cs = await buyers(6)
    for i, c in enumerate(cs):
        assert (await add(c, lasts[i % 3])).status_code == 200

    async def seed():
        async with session_factory() as s, s.begin():
            await seed_catalog(s)

    *rs, _ = await asyncio.gather(*(checkout(c) for c in cs), seed())
    assert {r.status_code for r in rs} <= {201, 409}, [r.text for r in rs]
    await never_oversold()


async def seed_once():
    async with session_factory() as s, s.begin():
        await seed_catalog(s)


async def inverted_pair():
    """Two shared shelf rows of one shop that the seed's upsert lists in the opposite order to their ids: (low, high)."""
    async with session_factory() as s:
        shops = {sh.name: sh for sh in await s.scalars(select(Shop))}
        ids = {(sh, v): i for i, sh, v in await s.execute(
            select(Stock.id, Stock.shop_id, Stock.variant_id).where(Stock.user_id.is_(None)))}
        seen = {}
        for r in await shelf_rows(s, shops):
            i = ids[r["shop_id"], r["variant_id"]]
            if (high := max(seen.get(r["shop_id"], []), default=i)) > i:
                return str(i), str(high)
            seen.setdefault(r["shop_id"], []).append(i)
    raise AssertionError("no shop has an inverted pair of shelf rows")


async def lock_wait():
    """Until a session of this database waits for a row lock."""
    async with session_factory() as s:
        for _ in range(500):
            if await s.scalar(text("SELECT count(*) FROM pg_stat_activity "
                                   "WHERE datname = current_database() AND wait_event_type = 'Lock'")):
                return
            await asyncio.sleep(0.01)
    raise AssertionError("nobody waits for a lock")


@pytest.mark.parametrize("run", RUNS)
async def test_seed_takes_shelf_rows_in_id_order(run):
    """#301: a checkout holds the lower row of a pair the seed lists high first, the seed starts, then the checkout
    takes the higher row. The seed must wait at the lower row without holding the higher one: no deadlock."""
    low, high = map(uuid.UUID, await inverted_pair())
    async with session_factory() as buyer, buyer.begin():
        await stock.lock(buyer, [low])
        seed = asyncio.create_task(seed_once())
        await lock_wait()
        await stock.lock(buyer, [low, high])  # a deadlock aborts this or the seed
    await seed
    await never_oversold()


@pytest.mark.parametrize("run", RUNS)
async def test_seed_during_multi_line_checkouts(buyers, run):
    """#301: carts of two lines the seed lists in the opposite order to their ids, checked out while the seed runs."""
    pair = await inverted_pair()
    for s in pair:
        await set_stock(s, quantity=2)
    cs = await buyers(4)
    for c in cs:
        for s in reversed(pair):
            assert (await add(c, s)).status_code == 200
    *rs, _ = await asyncio.gather(*(checkout(c) for c in cs), seed_once())
    assert {r.status_code for r in rs} <= {201, 409}, [r.text for r in rs]  # a deadlock would be a 500
    await never_oversold()
