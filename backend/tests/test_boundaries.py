import json
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI
from sqlalchemy.exc import IntegrityError

from app.errors import MAX_BODY, install
from app.settings import settings

JSON = {"content-type": "application/json"}
TOO_LARGE = {"message": "Request is too large", "field": None, "code": None}


def login_body(size):
    """Login JSON of exactly `size` bytes (padded with an extra field)."""
    base = {"email": "nobody@example.com", "password": "wrong-pass-1", "pad": ""}
    base["pad"] = "x" * (size - len(json.dumps(base)))
    body = json.dumps(base).encode()
    assert len(body) == size
    return body


def own_origin():
    u = urlsplit(settings.app_url)
    return f"{u.scheme}://{u.netloc}"


def assert_api_headers(r):
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_body_over_16kb_with_length(client):
    r = await client.post("/api/auth/login", content=login_body(MAX_BODY + 1), headers=JSON)
    assert r.status_code == 413 and r.json() == TOO_LARGE
    assert_api_headers(r)


async def test_body_over_16kb_streamed(client):
    pulled = 0

    async def chunks():  # no Content-Length: the app only sees the bytes it pulls
        nonlocal pulled
        for _ in range(1000):
            pulled += 1
            yield b"x" * 1024

    r = await client.post("/api/auth/login", content=chunks(), headers=JSON)
    assert "content-length" not in r.request.headers
    assert r.status_code == 413 and r.json() == TOO_LARGE
    assert pulled <= MAX_BODY // 1024 + 2  # stopped right after the limit, the rest was never read


async def test_body_at_limit_passes(client):
    r = await client.post("/api/auth/login", content=login_body(MAX_BODY), headers=JSON)
    assert r.status_code == 401


async def test_foreign_origin_rejected(client):
    r = await client.post("/api/auth/logout", headers={"origin": "https://evil.example"})
    assert r.status_code == 403 and r.json() == {"message": "Forbidden origin", "field": None, "code": None}
    assert_api_headers(r)
    r = await client.patch("/api/me", json={"name": "x"}, headers={"origin": "null"})
    assert r.status_code == 403


async def test_own_origin_and_no_origin_pass(client):
    assert (await client.post("/api/auth/logout", headers={"origin": own_origin()})).status_code == 204
    assert (await client.post("/api/auth/logout")).status_code == 204


async def test_allowed_origins_list(client, monkeypatch):
    monkeypatch.setattr(settings, "allowed_origins", "http://a:1, http://b:2/")
    for origin in ("http://a:1", "http://b:2"):
        assert (await client.post("/api/auth/logout", headers={"origin": origin})).status_code == 204
    assert (await client.post("/api/auth/logout", headers={"origin": "http://c:3"})).status_code == 403


async def test_get_ignores_origin(client):
    assert (await client.get("/api/health", headers={"origin": "https://evil.example"})).status_code == 200


async def test_api_headers(client):
    for r in (
        await client.get("/api/health"),
        await client.get("/api/auth/session"),  # 401
        await client.get("/api/nope"),  # 404
        await client.post("/api/auth/login", content="x", headers={"content-type": "text/plain"}),  # 415
    ):
        assert_api_headers(r)


async def test_bad_content_length(client):
    for value in ("abc", "-1"):
        r = await client.post("/api/auth/logout", headers={"content-length": value})
        assert r.request.headers["content-length"] == value
        assert r.status_code == 400 and r.json() == {"message": "Invalid Content-Length", "field": None, "code": None}
        assert_api_headers(r)


async def test_origins_case_insensitive(client, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "http://MyHost:3000/path")
    assert (await client.post("/api/auth/logout", headers={"origin": "http://myhost:3000"})).status_code == 204
    monkeypatch.setattr(settings, "allowed_origins", "HTTP://Phone.Local:3000")
    assert (await client.post("/api/auth/logout", headers={"origin": "http://phone.local:3000"})).status_code == 204


async def test_unhandled_error_is_500_json_without_details():
    a = FastAPI()
    install(a)

    @a.get("/boom")
    async def boom():
        raise RuntimeError("db password in traceback")

    @a.get("/duplicate")
    async def duplicate():  # an integrity error other than a deleted user's foreign key stays a 500
        raise IntegrityError("INSERT", {}, Exception("duplicate key value violates unique constraint"))

    # ServerErrorMiddleware re-raises after answering (so the server logs it); the transport must not.
    transport = httpx.ASGITransport(app=a, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        for url in ("/boom", "/duplicate"):
            r = await c.get(url)
            assert r.status_code == 500 and r.json() == {"message": "Internal server error", "field": None, "code": None}
            assert_api_headers(r)
