"""M6b catalog data: products, variants, shelves (seed, top-up, demo copy), search and the product screen's API."""
import os
import subprocess
import sys
import uuid
from datetime import timedelta

import asyncpg
import pytest
from sqlalchemy import delete, func, select, update

from app import cleanup, clock as clock_module, stock
from app.db import session_factory
from app.models import Order, OrderItem, Product, Shop, Stock, User, Variant
from app.seed import seed_catalog
from app.seed_data import SHOWCASE, catalog, shelves
from conftest import BACKEND, TEST_DB, _url
from test_auth import register
from test_demo import demo


@pytest.fixture(autouse=True)
async def seeded():
    async with session_factory() as s, s.begin():
        await seed_catalog(s)


def count(model, *where):
    async def run():
        async with session_factory() as s:
            return await s.scalar(select(func.count()).select_from(model).where(*where))
    return run()


async def snapshot():
    async with session_factory() as s:
        return sorted((str(r.shop_id), str(r.variant_id), r.price, r.quantity)
                      for r in await s.scalars(select(Stock)))


async def test_seed_twice_gives_the_same_rows_and_lowers_nothing():
    first = await snapshot()
    assert len(first) == len(shelves()) and await count(Product) == len(catalog()) == 42
    async with session_factory() as s, s.begin():
        await s.execute(update(Stock).values(quantity=Stock.quantity + 5))  # a restock the seed must not undo
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    second = await snapshot()
    assert [r[:3] for r in second] == [r[:3] for r in first]
    assert all(b == a + 5 for (*_, a), (*_, b) in zip(first, second))
    assert await count(Variant) == sum(len(c[4]) for c in catalog())


async def test_top_up_raises_a_low_quantity_and_counts_holding_lines(clock):
    clock.set(clock_module.now())
    async with session_factory() as s, s.begin():
        user = User(name="A", email="a@x.io", password_hash="x")
        s.add(user)
        await s.flush()
        rows = (await s.scalars(select(Stock).where(Stock.user_id.is_(None)).limit(3))).all()
        base = [r.quantity for r in rows]
        for r, n in zip(rows, (0, 0, base[2] + 50)):
            r.quantity = n
        paid = Order(user_id=user.id, shop_id=rows[1].shop_id, tracking_number="T1", address="a", lng=0, lat=0,
                     amount=1, taxes=0, discount=0, route=[], duration_s=1, payment_status="paid")
        s.add(paid)
        await s.flush()
        s.add(OrderItem(order_id=paid.id, stock_id=rows[1].id, quantity=3, product="p", variant="", unit_price=1))
        ids = [r.id for r in rows]
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    async with session_factory() as s:
        got = [(await s.get(Stock, i)).quantity for i in ids]
    assert got == [base[0], base[1] + 3, base[2] + 50]  # raised to base (+ the paid lines); a higher one stays


async def test_showcase_and_prices(client):
    await register(client)
    pid = next(p["id"] for p in (await client.get("/api/products", params={"q": "paracetamol"})).json())
    body = (await client.get(f"/api/products/{pid}")).json()
    assert body["options"] == ["Pack"] and [v["label"] for v in body["variants"]] == ["10 tablets", "20 tablets"]
    ten, twenty = body["variants"]
    assert [(o["shop"]["name"], o["price"], o["available"]) for o in ten["offers"]] == [
        ("Seaport Drugstore", 2.98, 25), ("Meds Pharmacy", 3.2, 12), ("Tribeca Care Pharmacy", 3.46, 4)]
    assert next(o for o in twenty["offers"] if o["shop"]["name"] == "Seaport Drugstore")["available"] == 2
    assert {o["flightMinutes"] for v in body["variants"] for o in v["offers"]} == {None}  # no order yet
    ibu = (await client.get("/api/products", params={"q": "ibuprofen"})).json()[0]
    offers = (await client.get(f"/api/products/{ibu['id']}")).json()["variants"][1]["offers"]
    assert {o["shop"]["name"]: o["available"] for o in offers} == {
        "Meds Pharmacy": 0, "Tribeca Care Pharmacy": 30, "Seaport Drugstore": 30}
    assert ("Meds Pharmacy", "Ibuprofen 200 mg", "20 tablets") in SHOWCASE
    assert {(o["shop"]["name"], o["shop"]["category"]) for o in ten["offers"]} == {
        ("Seaport Drugstore", "medicine"), ("Meds Pharmacy", "medicine"), ("Tribeca Care Pharmacy", "medicine")}


async def test_search(client):
    await register(client)
    every = (await client.get("/api/products")).json()
    assert len(every) == 42  # all fit the limit of 50
    para = (await client.get("/api/products", params={"q": " PARACET"})).json()
    assert [(p["name"], p["fromPrice"], p["shopCount"], p["shopName"]) for p in para] == [
        ("Paracetamol 500 mg", 2.98, 3, None)]
    assert para[0]["image"] == "/products/paracetamol-500-mg.jpg"
    assert para[0]["toPrice"] > para[0]["fromPrice"]  # several prices: the card says "from"
    jeans = (await client.get("/api/products", params={"q": "slim fit jeans"})).json()
    assert [(p["fromPrice"], p["toPrice"]) for p in jeans] == [(49, 49)]  # one price: the card says "$49"
    croissant = (await client.get("/api/products", params={"q": "croissant"})).json()
    assert [(p["shopCount"], p["shopName"]) for p in croissant] == [(1, "Colson Patisserie")] * 2
    food = (await client.get("/api/products", params={"category": "food"})).json()
    assert len(food) == 6
    assert (await client.get("/api/products", params={"q": "%"})).json() == []  # a wildcard is just text
    assert (await client.get("/api/products", params={"q": "_" * 3})).json() == []


async def test_out_of_stock_everywhere_is_listed(client):
    await register(client)
    async with session_factory() as s, s.begin():
        await s.execute(update(Stock).values(quantity=0))
    found = (await client.get("/api/products", params={"q": "paracetamol"})).json()
    assert len(found) == 1 and found[0]["shopCount"] == 3
    offers = (await client.get(f"/api/products/{found[0]['id']}")).json()["variants"][0]["offers"]
    assert {o["available"] for o in offers} == {0}


async def test_unknown_product_is_404(client):
    await register(client)
    for pid in (str(uuid.uuid4()), "nope"):
        assert (await client.get(f"/api/products/{pid}")).status_code == 404
    client.cookies.clear()
    assert (await client.get("/api/products")).status_code == 401


async def test_flight_minutes_follow_the_latest_order(client):
    await demo(client)  # a guest has orders
    pid = (await client.get("/api/products", params={"q": "paracetamol"})).json()[0]["id"]
    offers = (await client.get(f"/api/products/{pid}")).json()["variants"][0]["offers"]
    assert all(isinstance(o["flightMinutes"], int) and o["flightMinutes"] >= 1 for o in offers)


async def test_demo_guest_sees_its_own_shelves_only(client):
    async with session_factory() as s:
        shared = await s.scalar(select(func.count()).select_from(Stock))
    guest = await demo(client)
    guest_stock = await count(Stock, Stock.user_id.is_not(None))
    assert guest_stock == shared == len(shelves())
    pid = (await client.get("/api/products", params={"q": "paracetamol"})).json()[0]["id"]
    ids = {o["stockId"] for v in (await client.get(f"/api/products/{pid}")).json()["variants"] for o in v["offers"]}
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == guest["email"]))
        mine = set(map(str, await s.scalars(select(Stock.id).where(Stock.user_id == uid))))
        assert ids and ids <= mine
        await s.execute(update(Stock).where(Stock.user_id == uid).values(quantity=1, price=99))  # the guest's own change...
        await s.commit()
    assert (await client.get("/api/products", params={"q": "paracetamol"})).json()[0]["toPrice"] == 99
    client.cookies.clear()
    await register(client, email="reg@x.io")  # ...is not seen by a registered user, who sees the shared rows
    ids2 = {o["stockId"] for v in (await client.get(f"/api/products/{pid}")).json()["variants"] for o in v["offers"]}
    assert ids2 and not ids2 & mine
    offers = (await client.get(f"/api/products/{pid}")).json()["variants"][0]["offers"]
    assert max(o["available"] for o in offers) == 25
    assert (await client.get("/api/products", params={"q": "paracetamol"})).json()[0]["toPrice"] < 99


async def test_cleanup_deletes_a_demo_account_with_its_shelves(client, clock):
    clock.set(clock_module.now())
    guest = await demo(client)
    async with session_factory() as s, s.begin():
        uid = await s.scalar(select(User.id).where(User.email == guest["email"]))
        order = await s.scalar(select(Order).where(Order.user_id == uid).limit(1))
        row = await s.scalar(select(Stock).where(Stock.user_id == uid).limit(1))
        s.add(OrderItem(order_id=order.id, stock_id=row.id, quantity=1, product="p", variant="", unit_price=1))
    shared = await count(Stock, Stock.user_id.is_(None))
    clock.advance(25 * 3600)
    assert (await cleanup.run())["demo_users"] == 1
    assert await count(Stock, Stock.user_id.is_not(None)) == 0 and await count(OrderItem) == 0
    assert await count(Stock, Stock.user_id.is_(None)) == shared


async def test_stock_rows_are_unique_per_owner_and_never_negative():
    async with session_factory() as s, s.begin():
        row = await s.scalar(select(Stock).where(Stock.user_id.is_(None)).limit(1))
        s.add(Stock(shop_id=row.shop_id, variant_id=row.variant_id, user_id=None, price=1, quantity=1))
        with pytest.raises(Exception, match="stock_shop_id_variant_id_user_id_key"):
            await s.flush()
    async with session_factory() as s, s.begin():
        with pytest.raises(Exception, match="quantity"):
            await s.execute(update(Stock).values(quantity=-1))


def alembic(db, *args):
    env = {**os.environ, "DATABASE_URL": _url.set(database=db).render_as_string(hide_password=False)}
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, check=True, env=env)


async def test_migration_goes_up_over_orders_and_down_again():
    db = f"{TEST_DB}_mig"
    dsn = _url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    admin = await asyncpg.connect(dsn)
    await admin.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
    await admin.execute(f'CREATE DATABASE "{db}"')
    c = None
    try:
        alembic(db, "upgrade", "0017")
        c = await asyncpg.connect(_url.set(drivername="postgresql", database=db).render_as_string(hide_password=False))
        uid, sid = uuid.uuid4(), uuid.uuid4()
        await c.execute("INSERT INTO users (id, name, email, password_hash, city, avatar_url, created_at) "
                        "VALUES ($1, 'A', 'a@x.io', 'x', '', '', now())", uid)
        await c.execute("INSERT INTO shops (id, name, category, address, lng, lat) VALUES ($1, 's', 'food', 'a', 0, 0)", sid)
        await c.execute("INSERT INTO orders (id, user_id, shop_id, tracking_number, address, lng, lat, amount, taxes, "
                        "discount, route, duration_s, created_at) VALUES ($1, $2, $3, 'T1', 'a', 0, 0, 5, 1, 0, '[]', 60, now())",
                        uuid.uuid4(), uid, sid)
        alembic(db, "upgrade", "head")
        assert await c.fetchrow("SELECT goods_total, held_until FROM orders") == (0, None)
        assert await c.fetchval("SELECT count(*) FROM order_items") == 0
        alembic(db, "downgrade", "0017")
        assert await c.fetchval("SELECT count(*) FROM orders") == 1
        assert await c.fetchval("SELECT to_regclass('stock')") is None
    finally:
        if c:
            await c.close()
        await admin.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
        await admin.close()
