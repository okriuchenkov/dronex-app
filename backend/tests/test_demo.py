import asyncio
import re
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, func, select

from app import clock, payments, stock
from app import demo as demo_module
from app.db import session_factory
from app.limits import Rule
from app.main import app
from app.models import Attempt, Card, Order, OrderItem, Payment, Product, Promo, Shop, Stock, User, Variant
from app.routers import auth as auth_router
from app.seed import DEMO_EMAIL, fill_demo, seed, seed_catalog
from app.seed_data import SHOWCASE
from app.stock import HOLD
from helpers import assert_never_oversold
from test_auth import PASSWORD, register
from test_me import send
from test_orders import WORTH

EMAIL = re.compile(r"demo-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}@demo\.dronex\.invalid")


@pytest.fixture(autouse=True)
async def catalog():
    async with session_factory() as s, s.begin():
        await seed_catalog(s)


def from_ip(ip):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def demo(client):
    r = await client.post("/api/auth/demo")
    assert r.status_code == 201, r.text
    return r.json()


async def test_demo_creates_and_signs_in(client):
    r = await client.post("/api/auth/demo")
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"email", "name"} and EMAIL.fullmatch(body["email"]) and body["name"] == "Julia Mayer"
    assert "dronex_session" in r.cookies
    assert (await client.get("/api/auth/session")).json() == body

    orders = (await client.get("/api/orders")).json()
    status = Counter(o["status"] for o in orders)
    assert status["awaiting_payment"] == 1 and status["in_progress"] == 2 and status["delivered"] >= 3
    assert len((await client.get("/api/history", params={"limit": 50})).json()["items"]) >= 18
    cards = [(c["brand"], c["last4"], c["exp"], c["isDefault"]) for c in (await client.get("/api/cards")).json()]
    assert sorted(cards) == [("visa", "0055", "09/28", True), ("visa", "8668", "03/29", False)]
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == body["email"]))
        assert user.is_demo and user.password_hash.startswith("$argon2")
        tracks = await s.scalars(select(Order.tracking_number).where(Order.user_id == user.id))
        assert all(re.fullmatch(r"[A-Z]{2}\d{9,10}[A-Z]{2}", t) for t in tracks)


async def test_demo_gets_its_own_shelves_with_the_account(client):
    body = await demo(client)
    async with session_factory() as s:
        shared = await s.scalar(select(func.count()).select_from(Stock).where(Stock.user_id.is_(None)))
        uid = await s.scalar(select(User.id).where(User.email == body["email"]))
        assert shared > 100 and await s.scalar(select(func.count()).select_from(Stock).where(Stock.user_id == uid)) == shared


async def test_two_demos_are_isolated(client):
    await seed("demo-pass-1")
    await demo(client)
    a = (await client.get("/api/orders")).json()
    async with from_ip("10.0.0.2") as other:
        await demo(other)
        b = (await other.get("/api/orders")).json()
        assert (await other.get(f"/api/orders/{a[0]['id']}")).status_code == 404
    assert (await client.get(f"/api/orders/{b[0]['id']}")).status_code == 404
    async with session_factory() as s:
        julia = await s.scalar(select(User.id).where(User.email == DEMO_EMAIL))
        mine = set(await s.scalars(select(Order.id).where(Order.user_id == julia)))
    assert not mine & {o["id"] for o in a + b}
    tracks = [o["trackingNumber"] for o in a + b]
    assert len(set(tracks)) == len(tracks)
    async with session_factory() as s:
        assert await s.scalar(select(func.count(func.distinct(Order.tracking_number)))) == \
            await s.scalar(select(func.count()).select_from(Order))


async def test_demo_limit_per_ip(client):
    for _ in range(5):
        await demo(client)
    r = await client.post("/api/auth/demo")
    assert r.status_code == 429 and "Retry-After" in r.headers
    async with from_ip("10.0.0.2") as other:  # another visitor is not affected
        await demo(other)


async def test_demo_parallel_does_not_exceed(client):
    rs = await asyncio.gather(*(client.post("/api/auth/demo") for _ in range(10)))
    assert sorted(r.status_code for r in rs) == [201] * 5 + [429] * 5
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(User).where(User.is_demo)) == 5


async def test_demo_global_cap(monkeypatch):
    monkeypatch.setattr(auth_router, "DEMO_ALL", Rule("demo_all", 3, timedelta(days=1)))
    for i in range(3):
        async with from_ip(f"10.0.1.{i}") as c:
            await demo(c)
    async with from_ip("10.0.1.9") as c:
        assert (await c.post("/api/auth/demo")).status_code == 429


async def test_demo_cannot_change_email(client):
    await demo(client)
    for pw in [PASSWORD, "demo-pass-1", None]:
        r = await send(client, "PATCH", "/api/me", {"email": "mine@x.io", "currentPassword": pw})
        assert r.status_code == 400 and r.json()["message"] == "Wrong password"


async def test_purge_old_demos(client, clock):
    clock.set(datetime.now(UTC))
    await seed("demo-pass-1")
    async with from_ip("10.0.0.3") as other:
        await register(other, email="bob@x.io")
        old = await demo(client)
        clock.advance(24 * 3600 + 1)
        async with from_ip("10.0.0.4") as c:
            await demo(c)
        assert (await client.get("/api/auth/session")).status_code == 401
        assert (await other.get("/api/auth/session")).status_code == 200
    async with session_factory() as s:
        emails = set(await s.scalars(select(User.email)))
        assert old["email"] not in emails and {DEMO_EMAIL, "bob@x.io"} <= emails
        assert await s.scalar(select(func.count()).select_from(User).where(User.is_demo)) == 1
        julia = await s.scalar(select(User.id).where(User.email == DEMO_EMAIL))
        assert await s.scalar(select(func.count()).select_from(Card).where(Card.user_id == julia)) == 2
        # only the new demo's orders and Julia's remain: the old demo's went with it
        assert await s.scalar(select(func.count()).select_from(Order)) == \
            2 * await s.scalar(select(func.count()).select_from(Order).where(Order.user_id == julia))


async def test_demo_without_catalog_is_503_and_free(client):
    async with session_factory() as s, s.begin():
        await s.execute(delete(Promo))
        await s.execute(delete(Shop))
    r = await client.post("/api/auth/demo")
    assert r.status_code == 503 and r.json() == {"message": "Demo is not available", "field": None, "code": None}
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt)) == 0  # no attempt used up
        assert await s.scalar(select(func.count()).select_from(User)) == 0


async def test_demo_retries_tracking_collision(client, monkeypatch):
    await seed("demo-pass-1")
    calls = []

    async def first_collides(s, user, shops, *, unique_tracking):
        calls.append(user.email)  # the first try reuses Julia's tracking numbers: the unique index rejects it
        await fill_demo(s, user, shops, unique_tracking=len(calls) > 1)

    monkeypatch.setattr(demo_module, "fill_demo", first_collides)
    body = await demo(client)
    assert len(calls) == 2 and body["email"] == calls[1]
    async with session_factory() as s:
        assert set(await s.scalars(select(User.email).where(User.is_demo))) == {calls[1]}
        assert await s.scalar(select(func.count()).select_from(Order)) == 2 * 24


async def test_demo_has_past_wind(client):
    """The assistant's main scenario is ready at once: the first parcel in the air already met a headwind."""
    await demo(client)
    flying = [o for o in (await client.get("/api/orders")).json() if o["status"] == "in_progress"]
    first = next(o for o in flying if o["trackingNumber"].startswith("FG"))
    track = (await client.get(f"/api/orders/{first['id']}/tracking")).json()
    assert [(e["kind"], e["delayS"]) for e in track["events"]] == [("wind", 90)]
    assert datetime.fromisoformat(track["events"][0]["at"]) < datetime.now(UTC)
    planned = datetime.fromisoformat(track["departsAt"]) + timedelta(hours=3)
    assert datetime.fromisoformat(track["eta"]) - planned == timedelta(seconds=90)
    async with session_factory() as s:  # Julia's seed keeps the drawn plan
        await seed("demo-pass-1")
        julia = await s.scalar(select(Order).where(Order.tracking_number == "FG345633445PN"))
        assert julia.events != [{"at": 0.01, "kind": "wind", "delayS": 90}]


async def seeded_lines(s, user_id):
    """Each of the user's orders with its lines, each line with the shelf row it took."""
    orders = list(await s.scalars(select(Order).where(Order.user_id == user_id)))
    rows = {r.id: r for r in await s.scalars(select(Stock).where(Stock.id.in_(
        [i.stock_id for o in orders for i in o.items])))}
    return orders, rows


async def assert_lines(s, user_id, owner):
    orders, rows = await seeded_lines(s, user_id)
    assert len(orders) == 24
    names = dict((await s.execute(select(Variant.id, Product.name).join(Product, Product.id == Variant.product_id))).all())
    labels = dict((await s.execute(select(Variant.id, Variant.label))).all())
    for o in orders:
        assert 1 <= len(o.items) <= 3, o.tracking_number
        for i in o.items:
            row = rows[i.stock_id]
            assert row.user_id == owner and row.shop_id == o.shop_id  # its own shop, on the right shelves
            assert (i.product, i.variant, i.unit_price) == (names[row.variant_id], labels[row.variant_id], row.price)
        assert o.goods_total == sum(i.unit_price * i.quantity for i in o.items) > 0
        pays = list(await s.scalars(select(Payment).where(Payment.order_id == o.id)))
        if o.payment_status == "unpaid":
            assert not pays and o.held_until == o.created_at + HOLD
        else:
            assert [p.amount_usd for p in pays] == [payments.total_usd(o)]
            assert payments.total_usd(o) == o.goods_total + o.amount - o.discount + o.taxes
    await assert_never_oversold(s)


async def test_a_guests_seeded_orders_have_lines_from_its_own_shelves(client):
    body = await demo(client)
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == body["email"]))
        await assert_lines(s, uid, uid)
    unpaid = next(o for o in (await client.get("/api/orders")).json() if o["status"] == "awaiting_payment")
    assert unpaid["lines"] and unpaid["goods"] > 0
    assert datetime.fromisoformat(unpaid["heldUntil"]) < datetime.now(UTC)  # "Reservation expired"; Pay re-arms it


async def test_julias_seeded_orders_hold_shared_stock_seed_after_seed(client):
    """Julia buys from the shared shelves; seeding again and again tops them up, so they are never oversold."""
    for _ in range(3):
        await seed("demo-pass-1")
        async with session_factory() as s:
            julia = await s.scalar(select(User.id).where(User.email == DEMO_EMAIL))
            await assert_lines(s, julia, None)
    for r in await rows_of(None):  # a seeded line never takes a showcase row ("4 left", "2 left", "Out of stock")
        assert (r.shop, r.product, r.label) not in SHOWCASE or r.held == 0


async def rows_of(owner):
    async with session_factory() as s:
        held = (select(OrderItem.stock_id, func.sum(OrderItem.quantity).label("n")).group_by(OrderItem.stock_id).subquery())
        return (await s.execute(
            select(Shop.name.label("shop"), Product.name.label("product"), Variant.label.label("label"),
                   func.coalesce(held.c.n, 0).label("held"))
            .select_from(Stock).join(Shop, Shop.id == Stock.shop_id).join(Variant, Variant.id == Stock.variant_id)
            .join(Product, Product.id == Variant.product_id).outerjoin(held, held.c.stock_id == Stock.id)
            .where(Stock.user_id.is_not_distinct_from(owner)))).all()


async def test_a_guests_checkout_changes_no_other_shelves(client):
    await seed("demo-pass-1")
    a = await demo(client)
    async with from_ip("10.0.0.2") as other:
        await demo(other)
    async with session_factory() as s:
        me = await s.scalar(select(User.id).where(User.email == a["email"]))
        theirs = select(Stock.id).where(Stock.user_id.is_distinct_from(me))
        before = (await s.execute(select(Stock.id, Stock.quantity).where(Stock.id.in_(theirs)))).all()
        others = [i for i, _ in before]
        left = await stock.available(s, others, clock.now())
        mine = await s.scalar(select(Stock.id).join(Variant, Variant.id == Stock.variant_id)
                              .join(Product, Product.id == Variant.product_id)
                              .where(Stock.user_id == me, Product.name == "Cough syrup").limit(1))
    assert (await client.post("/api/cart/items", json={"stockId": str(mine), "quantity": 5})).status_code == 200
    r = await client.post("/api/orders", json={"address": WORTH})
    assert r.status_code == 201, r.text
    async with session_factory() as s:
        assert (await s.execute(select(Stock.id, Stock.quantity).where(Stock.id.in_(theirs)))).all() == before
        assert await stock.available(s, others, clock.now()) == left
        assert (await stock.available(s, [mine], clock.now()))[mine] == 30 - 5 - await s.scalar(
            select(func.coalesce(func.sum(OrderItem.quantity), 0)).join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.stock_id == mine, Order.payment_status == "paid"))


async def pay_seeded_unpaid(client, user_id, owner):
    """The seeded unpaid order: its hold is over; Pay re-arms it on the owner's shelves and goes through."""
    o = next(o for o in (await client.get("/api/orders")).json() if o["status"] == "awaiting_payment")
    assert datetime.fromisoformat(o["heldUntil"]) < datetime.now(UTC) and o["goods"] > 0
    card = (await client.get("/api/cards")).json()[0]["id"]
    r = await client.post(f"/api/orders/{o['id']}/pay", json={"method": "card", "cardId": card, "version": o["version"]})
    assert r.status_code == 200, r.text
    async with session_factory() as s:
        order = await s.get(Order, uuid.UUID(o["id"]))
        assert order.payment_status == "paid" and order.held_until > datetime.now(UTC) - timedelta(minutes=1)
        assert {r.user_id for r in await s.scalars(select(Stock).where(Stock.id.in_([i.stock_id for i in order.items])))} == {owner}
        [p] = await s.scalars(select(Payment).where(Payment.order_id == order.id))
        assert p.amount_usd == payments.total_usd(order) == order.goods_total + order.amount + order.taxes
        await assert_never_oversold(s)


async def test_seeded_unpaid_order_is_paid_after_a_rearm(client):
    body = await demo(client)
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == body["email"]))
    await pay_seeded_unpaid(client, uid, uid)
    client.cookies.clear()
    await seed("demo-pass-1")
    r = await client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "demo-pass-1"})
    assert r.status_code == 200, r.text
    async with session_factory() as s:
        julia = await s.scalar(select(User.id).where(User.email == DEMO_EMAIL))
    await pay_seeded_unpaid(client, julia, None)
