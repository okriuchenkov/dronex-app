import asyncio
import re
from collections import Counter
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, func, select

from app import demo as demo_module
from app.db import session_factory
from app.limits import Rule
from app.main import app
from app.models import Attempt, Card, Order, Promo, Shop, Stock, User
from app.routers import auth as auth_router
from app.seed import DEMO_EMAIL, fill_demo, seed, seed_catalog
from test_auth import PASSWORD, register
from test_me import send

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
