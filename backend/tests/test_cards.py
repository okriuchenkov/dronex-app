import asyncio
import json
import re
from datetime import UTC, datetime

from sqlalchemy import String, select

from app.db import session_factory
from app.models import Card

CARD = {"holder": "Julia Mayer", "brand": "visa", "last4": "4242", "exp": "09/28"}


def send(client, method, url, body=None):
    # json.dumps escapes lone surrogates like a browser would; httpx's json= cannot encode them
    content = None if body is None else json.dumps(body)
    return client.request(method, url, content=content, headers={"content-type": "application/json"})


async def register(client, email="julia@gmail.com"):
    client.cookies.clear()
    body = {"name": "Julia", "email": email, "password": "secret-pass-1"}
    assert (await send(client, "POST", "/api/auth/register", body)).status_code == 201


async def add(client, **kw):
    r = await send(client, "POST", "/api/cards", {**CARD, **kw})
    assert r.status_code == 201, r.text
    return r.json()


async def test_add_list_first_is_default(client, clock):
    clock.set(datetime(2026, 12, 15, tzinfo=UTC))
    await register(client)
    assert (await client.get("/api/cards")).json() == []
    a = await add(client)
    assert set(a) == {"id", "brand", "last4", "holder", "exp", "isDefault"}
    assert a == {**CARD, "id": a["id"], "isDefault": True}
    clock.advance(1)
    b = await add(client, brand="mastercard", last4="0055", exp="12/26")  # this month is still valid
    assert b["isDefault"] is False
    assert [c["id"] for c in (await client.get("/api/cards")).json()] == [a["id"], b["id"]]

    assert (await send(client, "PUT", f"/api/cards/{b['id']}/default")).status_code == 204
    cards = (await client.get("/api/cards")).json()
    assert [(c["id"], c["isDefault"]) for c in cards] == [(b["id"], True), (a["id"], False)]


async def test_delete_default_moves_flag_to_newest(client, clock):
    clock.set(datetime(2026, 12, 15, tzinfo=UTC))
    await register(client)
    a = await add(client)
    clock.advance(1)
    b = await add(client, last4="1111")
    clock.advance(1)
    c = await add(client, last4="2222")
    r = await client.delete(f"/api/cards/{a['id']}")
    assert r.status_code == 204 and r.content == b""
    cards = (await client.get("/api/cards")).json()
    assert [(x["id"], x["isDefault"]) for x in cards] == [(c["id"], True), (b["id"], False)]
    assert (await client.delete(f"/api/cards/{b['id']}")).status_code == 204  # not default: flag stays
    assert [(x["id"], x["isDefault"]) for x in (await client.get("/api/cards")).json()] == [(c["id"], True)]
    assert (await client.delete(f"/api/cards/{c['id']}")).status_code == 204
    assert (await client.get("/api/cards")).json() == []


async def test_foreign_card_is_404(client):
    await register(client, "other@x.io")
    theirs = await add(client)
    await register(client)
    mine = await add(client)
    assert [c["id"] for c in (await client.get("/api/cards")).json()] == [mine["id"]]
    expected = {"message": "Card not found", "field": None, "code": None}
    for r in (await client.delete(f"/api/cards/{theirs['id']}"),
              await send(client, "PUT", f"/api/cards/{theirs['id']}/default"),
              await client.delete("/api/cards/00000000-0000-0000-0000-000000000000")):
        assert r.status_code == 404 and r.json() == expected
    async with session_factory() as s:
        flags = dict((await s.execute(select(Card.id, Card.is_default))).all())
    assert len(flags) == 2 and all(flags.values())  # nothing changed for either user


async def test_number_and_cvv_never_accepted(client):
    await register(client)
    for extra in ({"number": "4242424242424242"}, {"cvv": "123"}, {"isDefault": True}, {"userId": "x"}):
        r = await send(client, "POST", "/api/cards", {**CARD, **extra})
        assert r.status_code == 422 and r.json()["field"] == next(iter(extra)), r.text
        assert "4242424242424242" not in r.text
    for bad in ({"holder": "4242 4242 4242 4242"}, {"holder": "Julia 4242424242424242"},
                {"last4": "42424"}, {"last4": "424"}, {"last4": "４２４２"}, {"last4": "4242424242424242"}):
        r = await send(client, "POST", "/api/cards", {**CARD, **bad})
        assert r.status_code == 422 and r.json()["field"] == next(iter(bad)), r.text
        assert "4242" not in r.text

    await add(client)
    async with session_factory() as s:
        rows = (await s.execute(select(Card))).scalars().all()
    text_cols = [c.name for c in Card.__table__.columns if isinstance(c.type, String)]
    assert rows and {"brand", "last4", "holder", "exp"} <= set(text_cols)
    for row in rows:
        for col in text_cols:
            assert not re.search(r"\d{5}", re.sub(r"\W", "", getattr(row, col))), col


async def test_validation_fields(client, clock):
    clock.set(datetime(2026, 12, 15, tzinfo=UTC))
    await register(client)
    cases = [({"exp": "11/26"}, "exp"), ({"exp": "13/30"}, "exp"), ({"exp": "1/30"}, "exp"), ({"exp": "00/30"}, "exp"),
             ({"holder": "  "}, "holder"), ({"holder": "zzq\u0000"}, "holder"), ({"holder": "zzq\ud800"}, "holder"),
             ({"holder": "x" * 101}, "holder"), ({"brand": "amex"}, "brand"),
             ({"holder": "Julia\nMayer"}, "holder"), ({"holder": "Julia\tMayer"}, "holder"),
             ({"holder": "Julia\x01"}, "holder"), ({"holder": "Julia\x7f"}, "holder")]
    for patch, field in cases:
        r = await send(client, "POST", "/api/cards", {**CARD, **patch})
        assert r.status_code == 422 and r.json()["field"] == field, (patch, r.text)
        assert "zzq" not in r.text
    r = await send(client, "POST", "/api/cards", {**CARD, "exp": "11/26"})
    assert r.json() == {"message": "Check the expiry date", "field": "exp", "code": None}
    r = await send(client, "POST", "/api/cards", {**CARD, "holder": "x" * 101})
    assert r.json() == {"message": "String should have at most 100 characters", "field": "holder", "code": None}
    assert (await add(client, holder="  Julia  "))["holder"] == "Julia"
    r = await send(client, "POST", "/api/cards", {k: v for k, v in CARD.items() if k != "last4"})
    assert r.status_code == 422 and r.json()["field"] == "last4"


async def test_concurrent_first_cards_get_one_default(client):
    await register(client)
    rs = await asyncio.gather(*(send(client, "POST", "/api/cards", {**CARD, "last4": f"000{i}"}) for i in range(4)))
    assert all(r.status_code == 201 for r in rs)
    assert sum(c["isDefault"] for c in (await client.get("/api/cards")).json()) == 1


async def test_requires_session(client):
    assert (await client.get("/api/cards")).status_code == 401
    assert (await send(client, "POST", "/api/cards", CARD)).status_code == 401
