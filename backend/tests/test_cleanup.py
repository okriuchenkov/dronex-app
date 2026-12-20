import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select, update

from app import cleanup, fleet, order_actions
from app.db import session_factory
from app.main import app, lifespan
from app.models import Attempt, AuthSession, PasswordReset, RealtimeTicket, User
from app.seed import seed_catalog

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


async def test_cleanup_removes_only_old(clock):
    clock.set(T0)
    old, fresh = T0 - timedelta(days=2), T0 - timedelta(hours=1)
    async with session_factory() as s:
        u = User(email="a@b.co", name="A", password_hash="x")
        s.add(u)
        await s.flush()
        live = AuthSession(user_id=u.id, token_hash="live", expires_at=T0 + timedelta(days=1))
        s.add(live)
        await s.flush()
        s.add_all([
            AuthSession(user_id=u.id, token_hash="old", expires_at=T0 - timedelta(minutes=1)),
            PasswordReset(user_id=u.id, token_hash="old", created_at=old, expires_at=old + timedelta(minutes=30)),
            PasswordReset(user_id=u.id, token_hash="live", created_at=fresh, expires_at=T0 + timedelta(minutes=10)),
            Attempt(kind="login", key_hash="old", created_at=old),
            Attempt(kind="login", key_hash="fresh", created_at=fresh),
            RealtimeTicket(user_id=u.id, session_id=live.id, token_hash="old", expires_at=old),
            RealtimeTicket(user_id=u.id, session_id=live.id, token_hash="fresh", expires_at=fresh, used_at=fresh),
        ])
        await s.commit()
    assert await cleanup.run() == {"auth_sessions": 1, "password_resets": 1, "attempts": 1, "demo_users": 0,
                                   "realtime_tickets": 1, "assistant_threads": 0}
    async with session_factory() as s:
        assert [r.token_hash for r in await s.scalars(select(AuthSession))] == ["live"]
        assert [r.token_hash for r in await s.scalars(select(PasswordReset))] == ["live"]
        assert [r.key_hash for r in await s.scalars(select(Attempt))] == ["fresh"]
        assert [r.token_hash for r in await s.scalars(select(RealtimeTicket))] == ["fresh"]


async def test_cleanup_removes_old_demo_users(clock):
    clock.set(T0)
    async with session_factory() as s:
        s.add_all([
            User(email="old-demo@demo.dronex.invalid", name="D", password_hash="x", is_demo=True,
                 created_at=T0 - timedelta(days=1, seconds=1)),
            User(email="new-demo@demo.dronex.invalid", name="D", password_hash="x", is_demo=True,
                 created_at=T0 - timedelta(hours=23)),
            User(email="old@x.io", name="U", password_hash="x", created_at=T0 - timedelta(days=30)),
        ])
        await s.commit()
    assert (await cleanup.run())["demo_users"] == 1
    async with session_factory() as s:
        assert set(await s.scalars(select(User.email))) == {"new-demo@demo.dronex.invalid", "old@x.io"}


async def test_cleanup_runs_on_startup(monkeypatch):
    calls = []

    async def fake():
        calls.append(1)

    monkeypatch.setattr(cleanup, "run", fake)
    async with lifespan(app):
        pass
    assert calls == [1]


async def test_startup_survives_cleanup_failure(monkeypatch, caplog):
    async def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(cleanup, "run", boom)
    with caplog.at_level(logging.ERROR):
        async with lifespan(app):
            pass
    assert "cleanup failed" in caplog.text


# #349: the cleanup and a payment, refund or re-arm in an old demo account. These paths hold the order and then need
# the users row (the FK check of their payments / refund / promo row); the cleanup must not wait for the order while
# it holds that row. The patched step blocks with the order locked until the cleanup has had its chance.
def at(ip):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False, client=(ip, 123)),
                             base_url="http://test")


async def old_demo(c):
    """A "Try demo" account made two days old, and its unpaid seeded order."""
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    assert (await c.post("/api/auth/demo")).status_code == 201
    async with session_factory() as s, s.begin():
        await s.execute(update(User).where(User.is_demo).values(created_at=func.now() - timedelta(days=2)))
    o = next(o for o in (await c.get("/api/orders")).json() if o["status"] == "awaiting_payment")
    return o, (await c.get("/api/cards")).json()[0]["id"]


def stall(monkeypatch, module, name, locked=lambda *a, **kw: True):
    """Replace module.name: the first call where `locked` holds runs, then stops until `go`; `held` says it stopped."""
    held, go, real = asyncio.Event(), asyncio.Event(), getattr(module, name)

    async def stalled(*a, **kw):
        out = await real(*a, **kw)
        if locked(*a, **kw) and not held.is_set():
            held.set()
            await go.wait()
        return out
    monkeypatch.setattr(module, name, stalled)
    return held, go


async def race(request, held, go, cleanup_call):
    """The request stops holding its order; the cleanup runs; then the request goes on."""
    req = asyncio.create_task(request)
    await asyncio.wait_for(held.wait(), 10)
    clean = asyncio.create_task(cleanup_call)
    await asyncio.sleep(0.5)  # without the fix the cleanup now waits for the order, holding the users row
    go.set()
    return await asyncio.wait_for(asyncio.gather(req, clean, return_exceptions=True), 10)


async def demo_users():
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(User).where(User.is_demo))


async def test_cleanup_skips_a_demo_account_paying_and_deletes_it_next_time(monkeypatch):
    async with at("10.0.1.1") as c:
        o, card = await old_demo(c)
        # fleet.launch runs after the order lock and before the payments insert (FOR KEY SHARE on the users row)
        held, go = stall(monkeypatch, fleet, "launch")
        pay = c.post(f"/api/orders/{o['id']}/pay", json={"method": "card", "cardId": card, "version": o["version"]})
        r, removed = await race(pay, held, go, cleanup.run())
        assert r.status_code == 200, r.text
        assert not isinstance(removed, BaseException), removed
        assert removed["demo_users"] == 0 and await demo_users() == 1
    assert (await cleanup.run())["demo_users"] == 1 and await demo_users() == 0


async def test_try_demo_skips_an_old_account_paying(monkeypatch):
    async with at("10.0.1.2") as c, at("10.0.1.3") as visitor:
        o, card = await old_demo(c)
        held, go = stall(monkeypatch, fleet, "launch")
        pay = c.post(f"/api/orders/{o['id']}/pay", json={"method": "card", "cardId": card, "version": o["version"]})
        r, new = await race(pay, held, go, visitor.post("/api/auth/demo"))
        assert (r.status_code, new.status_code) == (200, 201), (r.text, new.text)
        assert await demo_users() == 2
        assert (await visitor.post("/api/auth/demo")).status_code == 201  # the next purge takes it
        assert await demo_users() == 2


async def test_cleanup_skips_a_demo_account_refunding(monkeypatch):
    async with at("10.0.1.4") as c:
        o, card = await old_demo(c)
        r = await c.post(f"/api/orders/{o['id']}/pay", json={"method": "card", "cardId": card, "version": o["version"]})
        assert r.status_code == 200, r.text
        # a paid cancel: the order is locked, then the refund row is inserted (FOR KEY SHARE on the users row)
        held, go = stall(monkeypatch, order_actions, "own", lambda *a, lock=False: lock)
        r, removed = await race(c.post(f"/api/orders/{o['id']}/cancel"), held, go, cleanup.run())
        assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text
        assert not isinstance(removed, BaseException), removed
        assert removed["demo_users"] == 0 and await demo_users() == 1
    assert (await cleanup.run())["demo_users"] == 1 and await demo_users() == 0
