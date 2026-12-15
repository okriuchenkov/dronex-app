import json


def send(client, method, url, body):
    # json.dumps escapes lone surrogates like a browser would; httpx's json= cannot encode them
    return client.request(method, url, content=json.dumps(body), headers={"content-type": "application/json"})


async def register(client, email="julia@gmail.com", name="Julia"):
    r = await send(client, "POST", "/api/auth/register", {"name": name, "email": email, "password": "secret-pass-1"})
    assert r.status_code == 201


async def test_profile_read_and_update(client):
    await register(client)
    r = await client.get("/api/me")
    me = r.json()
    assert r.status_code == 200 and set(me) == {"id", "name", "email", "city", "avatarUrl"}
    assert me["name"] == "Julia" and me["email"] == "julia@gmail.com"

    r = await send(client, "PATCH", "/api/me", {"name": "  Julia Mayer "})
    assert r.status_code == 200 and r.json() == {**me, "name": "Julia Mayer"}
    r = await send(client, "PATCH", "/api/me", {"email": " Julia.M@Gmail.com "})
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
    assert r.status_code == 422 and r.json() == {"message": "Enter your name", "field": "name"}
    r = await send(client, "PATCH", "/api/me", {"email": "nope"})
    assert r.status_code == 422 and r.json() == {"message": "Enter a valid e-mail", "field": "email"}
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
        r = await send(client, "PATCH", "/api/me", {"email": email})
        assert r.status_code == 409 and r.json() == {"message": "This e-mail is already registered", "field": "email"}
    assert (await client.get("/api/me")).json()["email"] == "julia@gmail.com"


async def test_requires_session(client):
    assert (await client.get("/api/me")).status_code == 401
    assert (await send(client, "PATCH", "/api/me", {"name": "X"})).status_code == 401
