import asyncio
import json
import uuid
from datetime import timedelta

import httpx
import pytest
from fastapi import Request
from sqlalchemy import delete, func, select, text

from app import clock
from app.auth import current_user
from app.db import Base, session_factory
from app.errors import USER_FKS
from app.main import app
from app.models import (AssistantAction, AssistantMessage, AuthSession, CartItem, Drone, Order, PasswordReset, Payment, Promo, PromoRedemption, Stock, User)
from app.seed import seed_catalog
from test_auth import PASSWORD, login
from test_orders import WORTH


def send(client, method, url, body):
    # json.dumps escapes lone surrogates like a browser would; httpx's json= cannot encode them
    return client.request(method, url, content=json.dumps(body), headers={"content-type": "application/json"})


async def register(client, email="julia@gmail.com", name="Julia"):
    r = await send(client, "POST", "/api/auth/register", {"name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 201


async def test_profile_read_and_update(client):
    await register(client)
    r = await client.get("/api/me")
    me = r.json()
    assert r.status_code == 200 and set(me) == {"id", "name", "email", "city", "avatarUrl", "isDemo"}
    assert me["name"] == "Julia" and me["email"] == "julia@gmail.com"

    r = await send(client, "PATCH", "/api/me", {"name": "  Julia Mayer "})
    assert r.status_code == 200 and r.json() == {**me, "name": "Julia Mayer"}
    r = await send(client, "PATCH", "/api/me", {"email": " Julia.M@Gmail.com ", "currentPassword": PASSWORD})
    assert r.status_code == 200 and r.json()["email"] == "julia.m@gmail.com" and r.json()["name"] == "Julia Mayer"
    assert (await client.get("/api/me")).json()["email"] == "julia.m@gmail.com"
    # same address again (any case) is not a conflict with yourself
    assert (await send(client, "PATCH", "/api/me", {"email": "JULIA.M@gmail.com"})).status_code == 200
    # server-owned fields are ignored
    r = await send(client, "PATCH", "/api/me", {"id": "x", "city": "Paris", "avatarUrl": "http://evil"})
    assert r.status_code == 200 and r.json()["city"] == me["city"] and r.json()["avatarUrl"] == me["avatarUrl"]


async def test_is_demo_flag(client):
    await register(client)
    assert (await client.get("/api/me")).json()["isDemo"] is False
    async with session_factory() as s, s.begin():
        await seed_catalog(s)  # "Try demo" copies Julia's orders onto the shops
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("10.9.9.9", 1)), base_url="http://test") as other:
        assert (await other.post("/api/auth/demo")).status_code == 201
        assert (await other.get("/api/me")).json()["isDemo"] is True


async def test_profile_validation(client):
    await register(client)
    r = await send(client, "PATCH", "/api/me", {"name": "   "})
    assert r.status_code == 422 and r.json() == {"message": "Enter your name", "field": "name", "code": None}
    r = await send(client, "PATCH", "/api/me", {"email": "nope"})
    assert r.status_code == 422 and r.json() == {"message": "Enter a valid e-mail", "field": "email", "code": None}
    for body in ({"name": "zzq\u0000"}, {"name": "zzq\ud800"}, {"email": "zzq\ud800@x.io"},
                 {"name": "zzq\nX"}, {"name": "zzq\tX"}, {"name": "zzq\x01"}, {"name": "zzq\x9b"}):
        r = await send(client, "PATCH", "/api/me", body)
        assert r.status_code == 422 and r.json()["field"] == next(iter(body)) and "zzq" not in r.text
    assert (await client.get("/api/me")).json()["name"] == "Julia"


async def test_taken_email_is_409(client):
    await register(client, email="josé@x.io", name="Jose")
    client.cookies.clear()
    await register(client)
    # same normalization as sign-up: trim, lower case, NFC (the NFD twin is the same address)
    for email in (" JOSÉ@x.io ", "JOSE\u0301@x.io"):
        r = await send(client, "PATCH", "/api/me", {"email": email, "currentPassword": PASSWORD})
        assert r.status_code == 409 and r.json() == {"message": "This e-mail is already registered", "field": "email", "code": None}
    assert (await client.get("/api/me")).json()["email"] == "julia@gmail.com"


async def test_requires_session(client):
    assert (await client.get("/api/me")).status_code == 401
    assert (await send(client, "PATCH", "/api/me", {"name": "X"})).status_code == 401


WRONG = {"message": "Wrong password", "field": "currentPassword", "code": None}


def other_client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_email_change_needs_current_password(client):
    await register(client)
    for extra in ({}, {"currentPassword": None}, {"currentPassword": ""}, {"currentPassword": "wrong-pass-1"}):
        r = await send(client, "PATCH", "/api/me", {"name": "Julia M", "email": "new@x.io", **extra})
        assert r.status_code == 400 and r.json() == WRONG
    me = (await client.get("/api/me")).json()
    assert me["email"] == "julia@gmail.com" and me["name"] == "Julia"  # nothing saved, not even the name
    r = await send(client, "PATCH", "/api/me", {"email": "new@x.io", "currentPassword": PASSWORD})
    assert r.status_code == 200 and r.json()["email"] == "new@x.io"


async def test_wrong_password_before_taken_email(client):
    await register(client, email="taken@x.io", name="Other")
    client.cookies.clear()
    await register(client)
    r = await send(client, "PATCH", "/api/me", {"email": "taken@x.io", "currentPassword": "wrong-pass-1"})
    assert r.status_code == 400 and r.json() == WRONG


async def test_taken_email_with_password_is_409(client):
    await register(client, email="taken@x.io", name="Other")
    client.cookies.clear()
    await register(client)
    async with other_client() as other:
        await login(other)
        r = await send(client, "PATCH", "/api/me", {"email": "taken@x.io", "currentPassword": PASSWORD})
        assert r.status_code == 409 and r.json()["field"] == "email"
        assert (await other.get("/api/auth/session")).status_code == 200  # the session drop rolled back too


async def test_name_only_needs_no_password(client):
    await register(client)
    r = await send(client, "PATCH", "/api/me", {"name": "Julia Mayer"})
    assert r.status_code == 200 and r.json()["name"] == "Julia Mayer"


async def test_same_email_other_case_needs_no_password(client):
    await register(client, email="julia_mayer@gmail.com")
    async with other_client() as other:
        await login(other, "julia_mayer@gmail.com")
        r = await send(client, "PATCH", "/api/me", {"email": " JULIA_MAYER@gmail.com ", "name": "J"})
        assert r.status_code == 200 and r.json()["email"] == "julia_mayer@gmail.com"
        assert (await other.get("/api/auth/session")).status_code == 200


async def test_email_change_ends_other_sessions(client):
    await register(client)
    async with other_client() as other:
        await login(other)
        r = await send(client, "PATCH", "/api/me", {"email": "new@x.io", "currentPassword": PASSWORD})
        assert r.status_code == 200
        assert (await other.get("/api/auth/session")).status_code == 401
    assert (await client.get("/api/auth/session")).status_code == 200  # keep= spared the caller's own session


# POST /api/me/delete

PROCESSING = "A payment is still being processed. Try again in a few minutes."
ON_THE_WAY = "You have a delivery on the way. Cancel it or wait until it arrives."
CARD = {"holder": "Julia Mayer", "brand": "visa", "last4": "4242", "exp": "09/28"}


def delete_me(client, password=PASSWORD):
    return send(client, "POST", "/api/me/delete", {"currentPassword": password})


async def user_id(email="julia@gmail.com"):
    async with session_factory() as s:
        return await s.scalar(select(User.id).where(User.email == email))


async def leftovers(uid):
    """The user's rows in every table with a user_id column, and the user row: a table added later is covered too."""
    async with session_factory() as s:
        counts = {t.name: await s.scalar(select(func.count()).select_from(t).where(t.c.user_id == uid))
                  for t in Base.metadata.sorted_tables if "user_id" in t.c}
        counts["users"] = await s.scalar(select(func.count()).select_from(User).where(User.id == uid))
    return counts


async def add_order(uid, payment_status="unpaid", departs_in=None):
    """An order of the user. departs_in: paid, the drone leaves that long from now (negative: it left already)."""
    async with session_factory() as s, s.begin():
        shop = (await seed_catalog(s))["DXL"]
        o = Order(user_id=uid, shop_id=shop.id, tracking_number=f"T{uuid.uuid4().hex[:10]}", address="a", lng=0, lat=0,
                  amount=22, taxes=2, discount=0, route=[[0, 0], [1, 1]], duration_s=600, payment_status=payment_status)
        if departs_in is not None:
            o.paid_at, o.departs_at = clock.now(), clock.now() + departs_in
        s.add(o)
    return o


async def test_delete_account_removes_everything(client):
    await register(client)
    uid = await user_id()
    assert (await client.post("/api/realtime/ticket")).status_code == 200
    assert (await send(client, "POST", "/api/cards", CARD)).status_code == 201
    delivered = await add_order(uid, "paid", departs_in=timedelta(hours=-1))
    await add_order(uid)
    await add_order(uid, "cancelled")
    async with session_factory() as s, s.begin():
        now = clock.now()
        s.add_all([Payment(order_id=delivered.id, user_id=uid, provider="demo_card", kind="payment", status="success",
                           amount_usd=24),
                   PromoRedemption(promo_id=await s.scalar(select(Promo.id).limit(1)), user_id=uid, order_id=delivered.id),
                   PasswordReset(user_id=uid, token_hash="x", created_at=now, expires_at=now),
                   AssistantMessage(user_id=uid, role="user", text="hi"),
                   AssistantAction(user_id=uid, kind="cancel", payload={}, card={}, expires_at=now),
                   Drone(user_id=uid, code="DX-01")])  # an own fleet, as a demo account has
        shared = await s.scalar(select(Stock).limit(1))  # own shelves too, with a cart line on one
        mine = Stock(shop_id=shared.shop_id, variant_id=shared.variant_id, user_id=uid, price=1, quantity=1)
        s.add(mine)
        await s.flush()
        s.add(CartItem(user_id=uid, stock_id=mine.id, quantity=1))
    before = await leftovers(uid)
    assert all(before.values()), f"give the test a row in every user table, so it proves the cascade: {before}"
    old = client.cookies["dronex_session"]

    r = await delete_me(client)
    assert r.status_code == 204 and r.content == b""
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("dronex_session=") and "max-age=0" in cookie and "httponly" in cookie  # as logout does
    assert not any((await leftovers(uid)).values())

    client.cookies.set("dronex_session", old)
    assert (await client.get("/api/me")).status_code == 401
    client.cookies.clear()
    await register(client)  # the e-mail is free again
    assert await user_id() != uid


async def test_delete_requires_session(client):
    assert (await delete_me(client)).status_code == 401


async def test_delete_wrong_password_then_429(client):
    await register(client)
    uid = await user_id()
    for password in ("", "wrong-pass-1", "x" * 1024, "wrong-pass-2", "wrong-pass-3"):
        r = await delete_me(client, password)
        assert r.status_code == 400 and r.json() == WRONG
    r = await delete_me(client)  # the sixth try in 15 minutes, even with the right password
    assert r.status_code == 429
    assert (await leftovers(uid))["users"] == 1 and (await client.get("/api/me")).status_code == 200


async def test_demo_account_cannot_be_deleted(client):
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    assert (await client.post("/api/auth/demo")).status_code == 201
    r = await delete_me(client, "anything-1")
    assert r.status_code == 403 and r.json()["code"] == "demo_account"
    assert (await client.get("/api/me")).status_code == 200


@pytest.mark.parametrize("payment_status, departs_in, message", [
    ("pending", None, PROCESSING),
    ("cancelling", None, PROCESSING),
    ("paid", timedelta(seconds=20), ON_THE_WAY),  # waiting for takeoff
    ("paid", timedelta(seconds=-20), ON_THE_WAY),  # in flight
])
async def test_delete_refused_while_money_or_drone_moves(client, payment_status, departs_in, message):
    await register(client)
    uid = await user_id()
    await add_order(uid)  # an unpaid order alone would not stop it
    await add_order(uid, payment_status, departs_in)
    r = await delete_me(client)
    assert r.status_code == 409 and r.json() == {"message": message, "field": None, "code": None}
    assert (await leftovers(uid))["orders"] == 2 and (await client.get("/api/me")).status_code == 200


async def test_delete_refused_while_an_order_is_locked(client):
    """A payment or refund at work holds its order's lock: the deletion does not wait for it (holding the user row
    meanwhile could deadlock with it), it answers 409 at once and deletes nothing."""
    await register(client)
    uid = await user_id()
    order = await add_order(uid)
    async with session_factory() as s, s.begin():
        await s.execute(select(Order.id).where(Order.id == order.id).with_for_update())
        r = await asyncio.wait_for(delete_me(client), 5)
        assert r.status_code == 409 and r.json()["message"] == PROCESSING
    assert (await leftovers(uid))["orders"] == 1 and (await client.get("/api/me")).status_code == 200
    assert (await delete_me(client)).status_code == 204  # the lock is gone: deleted


def from_ip(ip):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def test_delete_races_card_payment():
    """Review Focus 1: deletion and a card payment at once end as "deleted, payment 401/404" or "paid, deletion 409",
    never as a paid order that vanishes."""
    seen = set()
    for i in range(20):
        async with from_ip(f"10.0.0.{i}") as c:  # sign-ups are limited per IP
            await register(c, email=f"race{i}@x.io")
            uid = await user_id(f"race{i}@x.io")
            card = (await send(c, "POST", "/api/cards", CARD)).json()["id"]
            order = await add_order(uid)

            async def pay():
                await asyncio.sleep(i * 0.01)  # deletion spends ~0.1 s on Argon2: shift the payment across it
                return await send(c, "POST", f"/api/orders/{order.id}/pay", {"cardId": card})

            d, p = await asyncio.gather(delete_me(c), pay())
            if d.status_code == 204:
                assert p.status_code in (401, 404), p.text
                assert not any((await leftovers(uid)).values())
            else:
                assert (d.status_code, p.status_code) == (409, 200), (d.text, p.text)
                assert d.json()["message"] in (ON_THE_WAY, PROCESSING)  # paid already, or caught paying
                async with session_factory() as s:
                    assert (await s.get(Order, order.id)).payment_status == "paid"
            seen.add((d.status_code, p.status_code))
    print("outcomes:", seen)


@pytest.fixture
def deleted_after_auth():
    """The account is deleted (committed) right after the request authenticated, before the route inserts."""
    async def gone(request: Request):
        async with session_factory() as s, s.begin():
            user = await current_user(s, request)
            await s.execute(delete(User).where(User.id == user.id))
        return user

    app.dependency_overrides[current_user] = gone
    yield
    del app.dependency_overrides[current_user]


async def test_inserts_for_an_account_deleted_mid_request_are_401(client, deleted_after_auth, caplog):
    """The insert's foreign key to users fails: "Sign in again" like any dead session, not a 500 with a traceback."""
    async with session_factory() as s, s.begin():
        shop = str((await seed_catalog(s))["DXL"].id)
    for i, (url, body, headers) in enumerate([
        ("/api/orders", {"shopId": shop, "address": WORTH}, {"Idempotency-Key": str(uuid.uuid4())}),  # the replay path
        ("/api/orders", {"shopId": shop, "address": WORTH}, {}),
        ("/api/cards", CARD, {}),
    ]):
        await register(client, email=f"gone{i}@x.io")
        r = await client.post(url, json=body, headers=headers)
        assert r.status_code == 401 and r.json()["message"] == "Sign in again", (url, r.text)
        assert await user_id(f"gone{i}@x.io") is None
    assert not [rec for rec in caplog.records if rec.levelno >= 40 or rec.exc_info]


def at(ip):
    """A client from its own address (sign-ups and logins are limited per IP) that keeps 500s as responses."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False, client=(ip, 123)),
                             base_url="http://test")


async def until_deleted(c, request):
    """The deletion, and `request` sent back to back until the deletion is answered: covers its whole window."""
    d = asyncio.create_task(delete_me(c))

    async def hammer():
        codes = []
        while not d.done():
            codes.append((await request()).status_code)
        return codes

    hs = await asyncio.gather(hammer(), hammer())
    return (await d).status_code, {code for h in hs for code in h}


async def test_ticket_racing_deletion_is_200_or_401_never_500():
    """No deadlock between the ticket's locks and the deletion's: only 200/401 for the tickets, 204/409 for it."""
    for i in range(20):
        async with at(f"10.0.1.{i}") as c:
            await register(c, email=f"tick{i}@x.io")
            d, tickets = await until_deleted(c, lambda: c.post("/api/realtime/ticket"))
            assert d in (204, 409) and tickets <= {200, 401}, (i, d, tickets)


async def test_login_racing_deletion_is_200_or_401_never_500():
    """A login purges the user's expired sessions: it must lock the user row before them, as the deletion does,
    or the two deadlock. Only 200/401 for the logins, 204/409 for the deletion."""
    for i in range(20):
        async with at(f"10.0.2.{i}") as c, at(f"10.0.3.{i}") as other:
            await register(c, email=f"login{i}@x.io")
            uid = await user_id(f"login{i}@x.io")
            async with session_factory() as s, s.begin():
                s.add_all(AuthSession(user_id=uid, token_hash=f"expired{i}-{n}", expires_at=clock.now() - timedelta(days=1))
                          for n in range(3))
            d, logins = await until_deleted(c, lambda: login(other, f"login{i}@x.io"))
            assert d in (204, 409) and logins <= {200, 401}, (i, d, logins)


def test_user_fks_are_the_database_ones():
    """errors.user_gone knows the foreign keys to users by name: the names it derives are the ones the migrations made."""
    async def names():
        async with session_factory() as s:
            return set(await s.scalars(text(
                "SELECT conname FROM pg_constraint WHERE contype = 'f' AND confrelid = 'users'::regclass")))
    assert asyncio.run(names()) == USER_FKS


async def test_deleting_an_account_with_an_unpaid_order_frees_its_goods(client):
    """Review focus 4 (M6b): the goods of an unpaid order are free for others the moment the account is gone."""
    from test_cart import PARA10, add, rows
    from test_checkout import checkout, never_oversold, set_stock
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=1)
    await register(client, "a@x.io")
    await add(client, para)
    assert (await checkout(client)).status_code == 201
    async with other_client() as b:
        await register(b, "b@x.io")
        await add(b, para)
        assert (await checkout(b)).status_code == 409
        assert (await delete_me(client)).status_code == 204
        assert (await checkout(b)).status_code == 201
    await never_oversold()
