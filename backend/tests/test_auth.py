import hashlib
import json
from datetime import timedelta

import httpx
from sqlalchemy import func, select

from app import auth
from app.db import session_factory
from app.main import app
from app.models import AuthSession, User
from app.settings import settings

PASSWORD = "secret-pass-1"


def post(client, url, body):
    # json.dumps escapes lone surrogates ("\\ud800") like a browser would; httpx's json= cannot encode them
    return client.post(url, content=json.dumps(body), headers={"content-type": "application/json"})


async def register(client, name="Julia", email="julia@gmail.com", password=PASSWORD):
    return await post(client, "/api/auth/register", {"name": name, "email": email, "password": password})


async def login(client, email="julia@gmail.com", password=PASSWORD):
    return await post(client, "/api/auth/login", {"email": email, "password": password})


async def test_register_login_session_logout(client):
    r = await register(client)
    assert r.status_code == 201 and r.json() == {"email": "julia@gmail.com", "name": "Julia"}
    assert client.cookies.get("dronex_session")
    assert (await client.get("/api/auth/session")).json() == {"email": "julia@gmail.com", "name": "Julia"}

    assert (await client.post("/api/auth/logout")).status_code == 204
    assert not client.cookies.get("dronex_session")
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(AuthSession)) == 0
    r = await client.get("/api/auth/session")
    assert r.status_code == 401 and r.json() == {"message": "Sign in again", "field": None, "code": None}

    r = await login(client)
    assert r.status_code == 200 and r.json()["email"] == "julia@gmail.com"
    assert (await client.get("/api/auth/session")).status_code == 200


async def test_email_is_case_and_space_insensitive(client):
    r = await register(client, email=" Julia@Gmail.com ")
    assert r.status_code == 201 and r.json()["email"] == "julia@gmail.com"
    client.cookies.clear()
    assert (await login(client, " JULIA@gmail.COM ")).status_code == 200
    r = await register(client, email="JULIA@gmail.com")
    assert r.status_code == 409 and r.json()["field"] == "email"
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(User)) == 1


async def test_wrong_password_and_unknown_email_look_the_same(client, monkeypatch):
    await register(client)
    client.cookies.clear()
    calls = []
    real = type(auth.hasher).verify  # slotted class: patch the method, not the instance
    monkeypatch.setattr(type(auth.hasher), "verify", lambda self, h, p: calls.append(h) or real(self, h, p))

    a, b = await login(client, "julia@gmail.com", "bad-pass1"), await login(client, "nobody@x.io", "bad-pass1")
    expected = {"message": "Wrong e-mail or password", "field": None, "code": None}
    assert a.status_code == b.status_code == 401 and a.json() == b.json() == expected
    assert len(calls) == 2  # unknown e-mail still pays for a hash check: timing does not reveal the account
    assert "set-cookie" not in a.headers and "set-cookie" not in b.headers


async def test_password_never_stored_plain(client):
    await register(client)
    async with session_factory() as s:
        h = await s.scalar(select(User.password_hash))
    assert h.startswith("$argon2id$") and PASSWORD not in h


async def test_cookie_flags_and_token_stored_hashed(client, monkeypatch):
    r = await register(client)
    cookie = r.headers["set-cookie"].lower()
    for flag in ("httponly", "samesite=lax", "path=/", "max-age=2592000"):
        assert flag in cookie
    assert "secure" not in cookie
    token = client.cookies["dronex_session"]
    assert len(token) >= 43  # 32 random bytes, base64url
    async with session_factory() as s:
        stored = await s.scalar(select(AuthSession.token_hash))
    assert stored == hashlib.sha256(token.encode()).hexdigest() and token not in stored
    assert token not in r.text

    monkeypatch.setattr(settings, "session_cookie_secure", True)
    r = await login(client)
    assert "secure" in r.headers["set-cookie"].lower()


async def test_expired_session_is_401_and_deleted(client, clock):
    clock.set(auth.clock.now())
    await register(client)
    clock.advance(timedelta(days=29).total_seconds())
    assert (await client.get("/api/auth/session")).status_code == 200
    clock.advance(timedelta(days=2).total_seconds())
    r = await client.get("/api/auth/session")
    assert r.status_code == 401 and r.json() == {"message": "Sign in again", "field": None, "code": None}
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(AuthSession)) == 0


async def test_login_drops_expired_sessions(client, clock):
    clock.set(auth.clock.now())
    await register(client)  # julia's session that will expire
    client.cookies.clear()
    await register(client, name="Other", email="other@x.io")  # someone else's session that will expire
    clock.advance(timedelta(days=20).total_seconds())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as other:
        assert (await login(other)).status_code == 200  # julia's second device: still valid at day 31
    clock.advance(timedelta(days=11).total_seconds())
    assert (await login(client)).status_code == 200
    async with session_factory() as s:
        def rows(email):
            return select(AuthSession.expires_at).join(User).where(User.email == email)
        julia = (await s.scalars(rows("julia@gmail.com"))).all()
        assert len(julia) == 2 and all(e > auth.clock.now() for e in julia)  # the valid one + the new one
        assert len((await s.scalars(rows("other@x.io"))).all()) == 1  # not julia's: untouched, though expired


async def test_forged_cookie_is_401(client):
    client.cookies.set("dronex_session", "forged")
    assert (await client.get("/api/auth/session")).status_code == 401


async def test_mutation_requires_json(client):
    r = await client.post("/api/auth/login", data={"email": "julia@gmail.com", "password": PASSWORD})
    assert r.status_code == 415
    r = await client.post("/api/auth/register", data={"name": "J", "email": "j@x.io", "password": PASSWORD})
    assert r.status_code == 415


async def test_validation_fields(client):
    r = await register(client, name="   ")
    assert r.status_code == 422 and r.json() == {"message": "Enter your name", "field": "name", "code": None}
    r = await register(client, password="1234567")
    assert r.status_code == 422 and r.json() == {"message": "Password must be at least 8 characters", "field": "password", "code": None}
    r = await register(client, email="not-an-email")
    assert r.status_code == 422 and r.json() == {"message": "Enter a valid e-mail", "field": "email", "code": None}
    r = await register(client, password="x" * 1025)
    assert r.status_code == 422 and r.json()["field"] == "password"


async def test_password_reset_is_202(client):
    r = await client.post("/api/auth/password-reset", json={"email": "nobody@x.io"})
    assert r.status_code == 202 and r.content == b""
    r = await client.post("/api/auth/password-reset", json={"email": "nope"})
    assert r.status_code == 422 and r.json()["field"] == "email"


async def test_seeded_demo_user_can_sign_in(client):
    from app.seed import DEMO_EMAIL, seed

    await seed("demo-pass-1")
    r = await login(client, DEMO_EMAIL.upper(), "demo-pass-1")
    assert r.status_code == 200 and r.json() == {"email": DEMO_EMAIL, "name": "Julia Mayer"}


async def test_nul_and_lone_surrogates_never_500(client):
    bad_name = await register(client, name="zzq\u0000")
    bad_reg_email = await register(client, email="zzq\ud800@x.io")
    assert bad_name.status_code == bad_reg_email.status_code == 422
    assert bad_name.json()["field"] == "name" and bad_reg_email.json()["field"] == "email"
    assert (await register(client, password="zzqzzqzzq\u0000")).json()["field"] == "password"

    await register(client)
    client.cookies.clear()
    for r in (await login(client, "zzq\ud800@x.io"), await login(client, "julia@gmail.com", "zzqzzqzzq\ud800"),
              await login(client, "zzq\u0000@x.io"), await login(client, "julia@gmail.com", "zzqzzqzzq\u0000")):
        assert r.status_code == 401 and r.json() == {"message": "Wrong e-mail or password", "field": None, "code": None}
    for r in (bad_name, bad_reg_email):
        assert "zzq" not in r.text


async def test_verify_password_never_raises():
    assert await auth.verify_password(None, "\ud800") is False
    assert await auth.verify_password("not-a-hash", "x") is False


async def test_db_errors_do_not_leak_parameters():
    import pytest
    from sqlalchemy.exc import DBAPIError

    async with session_factory() as s:
        with pytest.raises(DBAPIError) as e:
            await s.execute(select(User).where(User.email == "zzq-secret\u0000"))
    assert "zzq-secret" not in str(e.value)


async def test_long_email_has_plain_message(client):
    r = await register(client, email="a" * 400 + "@x.io")
    assert r.status_code == 422 and r.json() == {"message": "Enter a valid e-mail", "field": "email", "code": None}


async def test_email_is_unicode_normalized(client):
    nfd, nfc = "josé@x.io", "josé@x.io"
    assert (await register(client, email=nfd)).json()["email"] == nfc
    client.cookies.clear()
    assert (await login(client, nfc)).status_code == 200
    assert (await register(client, email=nfc)).status_code == 409
