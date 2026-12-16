import json

import httpx

from app.main import app
from test_auth import PASSWORD, login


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
    assert r.status_code == 200 and set(me) == {"id", "name", "email", "city", "avatarUrl"}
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
