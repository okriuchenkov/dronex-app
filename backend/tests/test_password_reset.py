import asyncio
import hashlib
import logging
import re
import smtplib
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from app import mail
from app.db import session_factory
from app.main import app
from app.models import PasswordReset
from test_auth import PASSWORD, login, post, register

REAL_SEND = mail.send  # taken at import, before the autouse fixture swaps it for the outbox
NEW = "brand-new-pass-2"
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def ask(client, email="julia@gmail.com"):
    return post(client, "/api/auth/password-reset", {"email": email})


def confirm(client, token, password=NEW):
    return post(client, "/api/auth/password-reset/confirm", {"token": token, "password": password})


def token_of(letter):
    return re.search(r"token=([\w-]+)", letter["text"]).group(1)


async def user_with_link(client, outbox):
    await register(client)
    client.cookies.clear()
    await ask(client)
    return token_of(outbox[-1])


async def test_unknown_and_known_email_answer_the_same(client, outbox):
    await register(client)
    known, unknown = await ask(client), await ask(client, "nobody@example.org")
    for r in (known, unknown):
        assert r.status_code == 202 and r.content == b""
    assert known.headers.get("set-cookie") == unknown.headers.get("set-cookie")
    assert [m["to"] for m in outbox] == ["julia@gmail.com"]


async def test_email_is_normalized(client, outbox):
    await register(client)
    assert (await ask(client, " Julia@Gmail.com ")).status_code == 202
    assert [m["to"] for m in outbox] == ["julia@gmail.com"]


async def test_letter_has_link_and_ttl(client, outbox):
    await register(client)
    await ask(client)
    (letter,) = outbox
    assert letter["subject"] == "Reset your Dronex password"
    assert "http://localhost:3000/restore/new#token=" in letter["text"] and "30 minutes" in letter["text"]
    assert "?token=" not in letter["text"]  # the query string reaches server logs and Referer, the fragment does not


async def test_token_stored_hashed(client, outbox):
    token = await user_with_link(client, outbox)
    async with session_factory() as s:
        (row,) = (await s.scalars(select(PasswordReset))).all()
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str([getattr(row, c.key) for c in PasswordReset.__table__.columns])
    assert (row.expires_at - row.created_at).total_seconds() == 30 * 60 and row.used_at is None


async def test_rate_limit(client, outbox, clock):
    clock.set(T0)
    await register(client)

    async def step(seconds, expected):
        clock.advance(seconds)
        assert (await ask(client)).status_code == 202
        assert len(outbox) == expected

    await step(0, 1)
    await step(0, 1)  # again at once
    await step(61, 2)
    for n in (3, 4, 5):
        await step(61, n)
    await step(61, 5)  # five in the last hour
    await step(3600, 6)


async def test_concurrent_requests_send_one_letter(client, outbox):
    await register(client)
    rs = await asyncio.gather(*(ask(client) for _ in range(3)))
    assert [r.status_code for r in rs] == [202] * 3
    assert len(outbox) == 1


async def test_smtp_failure_still_202(client, monkeypatch, caplog):
    class Down:
        def __init__(self, *a, **kw):
            raise OSError("connection refused")

    monkeypatch.setattr(mail, "send", REAL_SEND)
    monkeypatch.setattr(smtplib, "SMTP", Down)
    await register(client)
    caplog.set_level(logging.DEBUG)
    r = await ask(client)
    assert r.status_code == 202 and r.content == b""
    assert "mail to gmail.com failed: OSError" in caplog.text
    assert "token" not in caplog.text and "restore/new" not in caplog.text


async def test_confirm_sets_password_and_signs_in(client, outbox):
    token = await user_with_link(client, outbox)
    r = await confirm(client, token)
    assert r.status_code == 200 and r.json() == {"email": "julia@gmail.com", "name": "Julia"}
    assert (await client.get("/api/auth/session")).status_code == 200
    client.cookies.clear()
    assert (await login(client, password=PASSWORD)).status_code == 401
    assert (await login(client, password=NEW)).status_code == 200


async def test_confirm_ends_all_old_sessions(client, outbox):
    await register(client)  # this client keeps its old session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as other:
        await ask(other)
        assert (await confirm(other, token_of(outbox[-1]))).status_code == 200
        assert (await other.get("/api/auth/session")).status_code == 200
    r = await client.get("/api/auth/session")
    assert r.status_code == 401


async def test_token_works_once(client, outbox):
    token = await user_with_link(client, outbox)
    assert (await confirm(client, token)).status_code == 200
    r = await confirm(client, token, "another-pass-3")
    assert r.status_code == 400 and r.json() == {"message": "This link is invalid or expired", "field": None, "code": None}


async def test_only_newest_token_works(client, outbox, clock):
    clock.set(T0)
    first = await user_with_link(client, outbox)
    clock.advance(61)
    await ask(client)
    second = token_of(outbox[-1])
    assert first != second
    assert (await confirm(client, first)).status_code == 400
    assert (await confirm(client, second)).status_code == 200


async def test_token_expires_after_30_minutes(client, outbox, clock):
    clock.set(T0)
    token = await user_with_link(client, outbox)
    clock.advance(30 * 60 + 1)
    r = await confirm(client, token)
    assert r.status_code == 400 and r.json()["message"] == "This link is invalid or expired"
    client.cookies.clear()
    assert (await login(client, password=PASSWORD)).status_code == 200


async def test_short_password_keeps_token(client, outbox):
    token = await user_with_link(client, outbox)
    r = await confirm(client, token, "short")
    assert r.status_code == 422 and r.json() == {"message": "Password must be at least 8 characters", "field": "password", "code": None}
    assert (await confirm(client, token)).status_code == 200


async def test_garbage_token(client):
    r = await confirm(client, "x")
    assert r.status_code == 400 and r.json() == {"message": "This link is invalid or expired", "field": None, "code": None}
    r = await confirm(client, "x" * 201)
    assert r.status_code == 422 and r.json()["field"] == "token"
    assert (await confirm(client, "x\ud800")).status_code == 422
    assert not client.cookies.get("dronex_session")


async def test_concurrent_confirm_one_wins(client, outbox):
    token = await user_with_link(client, outbox)
    rs = await asyncio.gather(confirm(client, token), confirm(client, token, "another-pass-3"))
    assert sorted(r.status_code for r in rs) == [200, 400]
