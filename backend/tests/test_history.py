from datetime import timedelta

from app import clock as c
from test_auth import post
from helpers import add_orders
from app.seed import seed
from test_orders import DEMO_PASS, signed_in


async def pages(client, **params):
    out, cursor = [], None
    while True:
        r = (await client.get("/api/history", params={**params, **({"cursor": cursor} if cursor else {})})).json()
        out.append(r["items"])
        cursor = r["nextCursor"]
        if not cursor:
            return out


async def test_pages_without_repeats_or_gaps_even_if_new_delivery_lands_between(client, clock):
    await seed(DEMO_PASS)  # shops
    now = c.now()
    clock.set(now)
    await post(client, "/api/auth/register", {"name": "Eve", "email": "eve@gmail.com", "password": "password-1"})
    await add_orders(25, start=now - timedelta(days=1), email="eve@gmail.com")
    first = (await client.get("/api/history")).json()
    assert len(first["items"]) == 10 and first["nextCursor"]
    await add_orders(1, start=now - timedelta(minutes=5), tag="NEW", email="eve@gmail.com")  # delivered after page 1
    rest = await pages(client, cursor=first["nextCursor"])
    ids = [o["id"] for o in first["items"]] + [o["id"] for p in rest for o in p]
    assert [len(p) for p in rest] == [10, 5] and len(ids) == len(set(ids)) == 25
    full = [o["trackingNumber"] for p in await pages(client) for o in p]
    assert full[0] == "NEW0000" and full[1:] == [f"T{i:04d}" for i in range(24, -1, -1)]


async def test_only_delivered_newest_first_and_ties_by_id(client, clock):
    await signed_in(client)
    now = c.now()
    clock.set(now)
    await add_orders(3, start=now - timedelta(hours=1), step=timedelta(0), tag="TIE")  # same delivery moment
    await add_orders(1, start=now, tag="LIVE")  # in flight: not history
    items = (await client.get("/api/history", params={"query": "TIE"})).json()["items"]
    assert len(items) == 3 and items == sorted(items, key=lambda o: o["id"], reverse=True)
    assert all(o["status"] == "delivered" for o in (await client.get("/api/history")).json()["items"])
    assert (await client.get("/api/history", params={"query": "LIVE"})).json()["items"] == []
    clock.advance(61)
    assert len((await client.get("/api/history", params={"query": "LIVE"})).json()["items"]) == 1


async def test_search_ignores_case_and_matches_shop_and_tracking(client, clock):
    await signed_in(client)
    now = c.now()
    clock.set(now)
    await add_orders(2, start=now - timedelta(hours=1), tag="ZZ", shop="DXL")
    by_shop = (await client.get("/api/history", params={"query": "dxl"})).json()["items"]
    assert {o["trackingNumber"] for o in by_shop} >= {"ZZ0000", "ZZ0001"}
    assert [o["trackingNumber"] for o in (await client.get("/api/history", params={"query": "zz0001"})).json()["items"]] == ["ZZ0001"]
    assert (await client.get("/api/history", params={"query": "%"})).json()["items"] == []  # wildcard is literal


async def test_bad_cursor_and_login(client):
    assert (await client.get("/api/history")).status_code == 401
    await signed_in(client)
    assert (await client.get("/api/history", params={"cursor": "!!!"})).status_code == 422


async def test_forged_cursor_and_bad_query_are_422_not_500(client):
    import base64
    await signed_in(client)
    enc = lambda v: base64.urlsafe_b64encode(v.encode()).decode()  # noqa: E731
    oid = "00000000-0000-0000-0000-000000000000"
    for at in ("0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59.999999-14:00", "2026-01-01T00:00:00", "2026-01-01"):
        r = await client.get("/api/history", params={"cursor": enc(f"{at}|{oid}")})
        assert r.status_code == 422, at
    assert (await client.get("/api/history", params={"cursor": "x" * 201})).status_code == 422
    assert (await client.get("/api/history", params={"query": "a\x00b"})).status_code == 422
    assert (await client.get("/api/history", params={"query": "a" * 101})).status_code == 422
