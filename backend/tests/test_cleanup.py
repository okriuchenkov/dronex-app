import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import cleanup
from app.db import session_factory
from app.main import app, lifespan
from app.models import Attempt, AuthSession, PasswordReset, RealtimeTicket, User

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
