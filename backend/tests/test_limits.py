import asyncio
import json
import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app import auth, limits
from app.db import session_factory
from app.main import app
from app.models import Attempt
from app.settings import settings
from test_auth import PASSWORD, login, post, register
from test_me import send

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
def too_many(kind):
    return {"message": "Too many attempts. Try again in 15 minutes.", "field": None, "code": kind}


@asynccontextmanager
async def from_ip(ip):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip, 123)), base_url="http://test") as c:
        yield c


def count_verify(monkeypatch):
    calls = []
    real = type(auth.hasher).verify  # slotted class: patch the method, not the instance
    monkeypatch.setattr(type(auth.hasher), "verify", lambda self, h, p: calls.append(h) or real(self, h, p))
    return calls


async def wrong(client, email="julia@gmail.com", **headers):
    return await client.post("/api/auth/login", content=json.dumps({"email": email, "password": "bad-pass-1"}),
                             headers={"content-type": "application/json", **headers})


async def signed_up(client):
    await register(client)
    client.cookies.clear()


async def test_login_limit_per_email_and_ip(client):
    await signed_up(client)
    for _ in range(5):
        assert (await wrong(client)).status_code == 401
    r = await wrong(client)
    assert r.status_code == 429 and r.json() == too_many("login_email_ip")
    assert 0 < int(r.headers["retry-after"]) <= 15 * 60
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert (await login(client)).status_code == 429  # the right password too, until the window ends


async def test_login_429_same_for_unknown_email(client, clock, monkeypatch):
    clock.set(T0)
    await signed_up(client)
    for email in ("julia@gmail.com", "nobody@x.io"):
        for _ in range(5):
            await wrong(client, email)
    calls = count_verify(monkeypatch)
    known, unknown = await wrong(client), await wrong(client, "nobody@x.io")
    assert known.status_code == unknown.status_code == 429 and known.json() == unknown.json() == too_many("login_email_ip")
    assert known.headers["retry-after"] == unknown.headers["retry-after"] == "900"
    assert calls == []  # over the limit the password is not checked at all


async def test_success_does_not_count(client):
    await signed_up(client)
    for _ in range(10):
        assert (await login(client)).status_code == 200
    assert (await wrong(client)).status_code == 401


async def test_window_slides(client, clock):
    clock.set(T0)
    await signed_up(client)
    for _ in range(5):
        await wrong(client)
    assert (await wrong(client)).status_code == 429
    clock.advance(15 * 60 + 1)
    assert (await wrong(client)).status_code == 401


async def test_login_limit_per_email_across_ips(client):
    await signed_up(client)
    for i in range(30):
        async with from_ip(f"10.0.0.{i}") as c:
            assert (await wrong(c)).status_code == 401
    async with from_ip("10.0.1.1") as c:
        r = await wrong(c)
    assert r.status_code == 429 and r.json()["message"] == "Too many attempts. Try again in 60 minutes."


async def test_forged_forwarded_for_ignored(client):
    await signed_up(client)
    for i in range(5):
        assert (await wrong(client, **{"x-forwarded-for": f"10.0.0.{i}"})).status_code == 401
    assert (await wrong(client, **{"x-forwarded-for": "10.0.0.9"})).status_code == 429
    # the forged addresses were not charged: a real client at one of them is not limited
    async with from_ip("10.0.0.1") as c:
        assert (await wrong(c)).status_code == 401


async def test_login_email_cannot_charge_an_ip(client):
    # The login e-mail is not validated: "e-mails" shaped like another rule's key must not reach that counter.
    await signed_up(client)
    for i in range(30):
        async with from_ip(f"10.9.0.{i}") as c:
            assert (await wrong(c, "10.1.2.3")).status_code == 401
    for i in range(5):
        async with from_ip(f"10.9.1.{i}") as c:
            await wrong(c, "julia@gmail.com|10.1.2.3")
            await wrong(c, '["julia@gmail.com", "10.1.2.3"]')
    async with from_ip("10.1.2.3") as c:
        assert (await wrong(c)).status_code == 401


async def test_parallel_wrong_logins(client, monkeypatch):
    await signed_up(client)
    calls = count_verify(monkeypatch)
    rs = await asyncio.gather(*(wrong(client) for _ in range(20)))
    assert sorted(r.status_code for r in rs) == [401] * 5 + [429] * 15
    assert len(calls) == 5


async def test_current_password_limit(client):
    await register(client)
    change = lambda pw: send(client, "PATCH", "/api/me", {"email": "new@x.io", "currentPassword": pw})  # noqa: E731
    for _ in range(5):
        assert (await change("wrong-pass-1")).status_code == 400
    r = await change("wrong-pass-1")
    assert r.status_code == 429 and r.json() == too_many("current_password") and int(r.headers["retry-after"]) > 0
    assert (await change(PASSWORD)).status_code == 429
    assert (await client.get("/api/me")).json()["email"] == "julia@gmail.com"


async def test_register_limit_per_ip(client):
    for i in range(10):
        assert (await register(client, email=f"u{i}@x.io")).status_code == 201
    r = await register(client, email="u10@x.io")
    assert r.status_code == 429 and r.json()["message"] == "Too many attempts. Try again in 60 minutes."


async def test_reset_request_limit_is_silent(client, outbox):
    await signed_up(client)
    for i in range(10):
        assert (await post(client, "/api/auth/password-reset", {"email": f"nobody{i}@x.io"})).status_code == 202
    r = await post(client, "/api/auth/password-reset", {"email": "julia@gmail.com"})
    assert r.status_code == 202 and r.content == b""
    assert outbox == []
    async with from_ip("10.0.0.1") as c:  # the same request from another address does send the letter
        await post(c, "/api/auth/password-reset", {"email": "julia@gmail.com"})
    assert [m["to"] for m in outbox] == ["julia@gmail.com"]


async def test_reset_confirm_limit(client):
    confirm = lambda: post(client, "/api/auth/password-reset/confirm", {"token": "x", "password": "new-pass-12"})  # noqa: E731
    for _ in range(20):
        assert (await confirm()).status_code == 400
    r = await confirm()
    assert r.status_code == 429 and r.json() == too_many("reset_confirm")


async def test_ip_factor(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_ip_factor", 2)
    for i in range(20):
        assert (await register(client, email=f"u{i}@x.io")).status_code == 201
    assert (await register(client, email="u20@x.io")).status_code == 429


async def test_keys_are_hashed(client):
    async with from_ip("10.1.2.3") as c:
        await register(c)
        assert (await send(c, "PATCH", "/api/me", {"email": "new@x.io", "currentPassword": "bad-pass-1"})).status_code == 400
        c.cookies.clear()
        await wrong(c)
        await post(c, "/api/auth/password-reset", {"email": "julia@gmail.com"})
        await post(c, "/api/auth/password-reset/confirm", {"token": "x", "password": "new-pass-12"})
    async with session_factory() as s:
        rows = (await s.scalars(select(Attempt))).all()
    assert {r.kind for r in rows} == {"register", "current_password", "login_email_ip", "login_ip", "login_email",
                                      "reset_request", "reset_confirm"}
    for r in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", r.key_hash)
        assert not any(x in f"{r.kind}{r.key_hash}" for x in ("10.1.2.3", "julia", "@"))


async def test_code_is_the_rule_with_the_longest_wait():
    short, long = limits.Rule("short", 1, timedelta(minutes=1)), limits.Rule("long", 1, timedelta(hours=1))
    async with session_factory() as s:
        await limits.hit(s, [(short, "k"), (long, "k")])
        try:
            await limits.hit(s, [(short, "k"), (long, "k")])
        except limits.ApiError as e:
            assert e.status == 429 and e.code == "long"
        else:
            raise AssertionError("no 429")
