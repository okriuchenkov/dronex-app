import asyncio
import logging
import time
from contextlib import ExitStack
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import delete, select, update
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import clock as c
from app import realtime
from app.db import session_factory
from app.main import HideTicket, app
from app.models import Order, RealtimeTicket, User
from app.seed import DEMO_EMAIL, seed
from app.settings import settings
from helpers import add_orders
from test_auth import post
from test_orders import DEMO_PASS, signed_in
from test_password_reset import ask, confirm, token_of

APP = "https://app.test"


@pytest.fixture
def ws(monkeypatch):
    """Starlette's TestClient (it speaks WebSocket) with the app's lifespan, so the broadcast task runs; ticks fast."""
    monkeypatch.setattr(realtime, "TICK", 0.02)
    monkeypatch.setattr(settings, "allowed_origins", APP)
    with TestClient(app) as tc:
        yield tc


async def ticket(client) -> str:
    r = await client.post("/api/realtime/ticket")
    assert r.status_code == 200 and r.json()["url"].endswith("/ws")
    return r.json()["ticket"]


def connect(ws, t, origin=APP, **headers):
    return ws.websocket_connect(f"/ws?ticket={t}", headers={"origin": origin, **headers} if origin else headers)


def refused(ws, t, origin=APP, **headers):
    with pytest.raises(WebSocketDisconnect) as e:
        with connect(ws, t, origin, **headers):
            pass  # entering means accepted: the server must close before that
    assert e.value.code == 1008


def until(conn, pred, n=500):
    for _ in range(n):
        m = conn.receive_json()
        if pred(m):
            return m
    raise AssertionError("message never came")


def ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


async def demo_id():
    async with session_factory() as s:
        return (await s.scalars(select(User.id).where(User.email == DEMO_EMAIL))).one()


async def test_ticket_needs_session_and_is_stored_hashed(client):
    assert (await client.post("/api/realtime/ticket")).status_code == 401
    await signed_in(client)
    t = await ticket(client)
    async with session_factory() as s:
        row = (await s.scalars(select(RealtimeTicket))).one()
    assert row.token_hash != t and len(t) >= 40 and row.used_at is None


async def test_ticket_drops_spent_and_dead_ones(client, clock, ws):
    clock.set(c.now())
    await signed_in(client)
    with connect(ws, await ticket(client)):  # spent
        pass
    await ticket(client)
    clock.advance(31)  # dead
    live = await ticket(client)
    async with session_factory() as s:
        assert len((await s.scalars(select(RealtimeTicket))).all()) == 1
    with connect(ws, live):
        pass


def closed_by_server(conn, uid):
    for _ in range(300):  # the registry first: waiting on the socket would hang if it is never closed
        if uid not in realtime.users:
            break
        time.sleep(0.01)
    else:
        raise AssertionError("still connected")
    with pytest.raises(WebSocketDisconnect) as e:
        until(conn, lambda m: False)
    assert e.value.code == 1008


async def test_logout_closes_connection(client, ws):
    await signed_in(client)
    with connect(ws, await ticket(client)) as conn:
        assert (await client.post("/api/auth/logout")).status_code == 204
        closed_by_server(conn, await demo_id())


async def test_password_reset_closes_connection(client, ws, outbox):
    await signed_in(client)
    with connect(ws, await ticket(client)) as conn:
        await ask(client, DEMO_EMAIL)
        assert (await confirm(client, token_of(outbox[-1]))).status_code == 200  # all old sessions end
        closed_by_server(conn, await demo_id())


async def test_deleted_user_closes_connection(client, ws):
    await signed_in(client)
    uid = await demo_id()
    with connect(ws, await ticket(client)) as conn:
        async with session_factory() as s:
            await s.execute(delete(User).where(User.id == uid))
            await s.commit()
        closed_by_server(conn, uid)


def test_ticket_hidden_in_uvicorn_log(caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        logging.getLogger("uvicorn.error").info('%s - "WebSocket %s" 403', "1.2.3.4:5", "/ws?ticket=abc-DEF_1&x=1")
    assert "abc-DEF_1" not in caplog.text and "/ws?ticket=***&x=1" in caplog.text
    assert any(isinstance(f, HideTicket) for f in logging.getLogger("uvicorn.access").filters)


async def test_ticket_once_and_expires(client, clock, ws):
    clock.set(c.now())
    await signed_in(client)
    t = await ticket(client)
    with connect(ws, t):
        refused(ws, t)  # Review Focus 4: a ticket another tab already used
    refused(ws, t)
    t2 = await ticket(client)
    clock.advance(31)
    refused(ws, t2)
    refused(ws, "nope")
    refused(ws, "")


async def test_foreign_origin_rejected(client, ws):
    await signed_in(client)
    t = await ticket(client)
    refused(ws, t, "https://evil.test")
    refused(ws, t, None)  # no Origin: not one of our pages
    with connect(ws, t):  # the ticket was not spent by the refusals: Origin is checked first
        pass


async def test_ws_needs_no_proxy_secret_but_api_does(client, monkeypatch, ws):
    await signed_in(client)
    monkeypatch.setattr(settings, "proxy_secret", "s")
    r = await client.post("/api/realtime/ticket", headers={"x-proxy-secret": "s"})
    with connect(ws, r.json()["ticket"]):
        pass
    assert (await client.get("/api/orders")).status_code == 403
    with pytest.raises(WebSocketDisconnect):  # no other WebSocket path, with or without the secret
        with ws.websocket_connect("/api/ws", headers={"origin": APP, "x-proxy-secret": "s"}):
            pass


async def test_subscribe_only_own_orders(client, clock, ws):
    clock.set(c.now())
    await signed_in(client)
    (demo_order,) = await add_orders(1, start=c.now(), duration_s=1000)
    await post(client, "/api/auth/register", {"name": "Eve", "email": "eve@gmail.com", "password": "password-1"})
    (eve_order,) = await add_orders(1, start=c.now(), duration_s=1000, email="eve@gmail.com", tag="E")
    with connect(ws, await ticket(client)) as conn:
        for oid in (demo_order, "junk", "00000000-0000-0000-0000-000000000000", eve_order):
            conn.send_json({"type": "subscribe", "orderId": oid})
        conn.send_text("not json")
        conn.send_bytes(b"\x00")
        ticks = [until(conn, lambda m: m["type"] == "tick") for _ in range(30)]
    assert {m["orderId"] for m in ticks} == {eve_order}
    assert set(ticks[0]) == {"type", "orderId", "position", "progress", "stage", "eta"}


async def test_tick_event_and_delivered(client, clock, ws):
    t0 = c.now()
    clock.set(t0 + timedelta(seconds=10))
    await signed_in(client)
    (oid,) = await add_orders(1, start=t0, duration_s=100, tag="R")
    async with session_factory() as s:
        await s.execute(update(Order).where(Order.tracking_number == "R0000").values(
            events=[{"at": 0.5, "kind": "hold", "delayS": 60}], delay_s=60))
        await s.commit()
    t = await ticket(client)
    with connect(ws, t) as conn, connect(ws, await ticket(client)) as other:
        conn.send_json({"type": "subscribe", "orderId": oid})
        m = until(conn, lambda m: m["type"] == "tick" and m["orderId"] == oid)
        assert m["stage"] == "sent" and ts(m["eta"]) == t0 + timedelta(seconds=100) and 0 < m["progress"] < 0.5
        clock.set(t0 + timedelta(seconds=51))
        m = until(conn, lambda m: m["type"] == "event" and m["orderId"] == oid)
        assert m["event"]["kind"] == "hold" and m["event"]["delayS"] == 60
        assert ts(m["eta"]) == t0 + timedelta(seconds=160)
        clock.set(t0 + timedelta(seconds=161))
        done = [until(conn, lambda m: m["orderId"] == oid and m["type"] in ("stage", "delivered")) for _ in "ab"]
        stage = next(m for m in done if m["type"] == "stage")
        assert stage["stage"] == "delivered" and ts(stage["at"]) == t0 + timedelta(seconds=160)
        assert {m["type"] for m in done} == {"stage", "delivered"}
        # a tab that did not subscribe still hears about the delivery (after its first-tick `order` greeting)
        assert until(other, lambda m: m["orderId"] == oid and m["type"] != "order") == {
            "type": "delivered", "orderId": oid, "trackingNumber": "R0000"}


async def test_order_status_message(client, clock, ws):
    clock.set(c.now())
    await signed_in(client)
    (oid,) = await add_orders(1, start=c.now(), duration_s=1000, tag="S")
    with connect(ws, await ticket(client)) as conn:
        conn.send_json({"type": "subscribe", "orderId": oid})
        until(conn, lambda m: m["type"] == "tick" and m["orderId"] == oid)
        async with session_factory() as s:
            await s.execute(update(Order).where(Order.tracking_number == "S0000").values(payment_status="cancelled"))
            await s.commit()
        assert until(conn, lambda m: m["type"] == "order" and m["orderId"] == oid)["status"] == "cancelled"
    assert realtime.TICK < 1  # patched here; in the app the broadcast runs once a second


def test_tick_is_one_second():
    assert realtime.TICK == 1


async def test_connection_cap(client, ws):
    await signed_in(client)
    with ExitStack() as stack:
        for _ in range(5):
            stack.enter_context(connect(ws, await ticket(client)))
        refused(ws, await ticket(client))
    with connect(ws, await ticket(client)):  # closed ones are counted out
        pass


async def test_ip_cap_uses_cloudflare_header_on_ws(client, monkeypatch, ws):
    monkeypatch.setattr(realtime, "PER_IP", 2)
    await signed_in(client)
    await post(client, "/api/auth/register", {"name": "Eve", "email": "eve@gmail.com", "password": "password-1"})
    a = {"cf-connecting-ip": "203.0.113.1"}
    with connect(ws, await ticket(client), **a), connect(ws, await ticket(client), **a):
        refused(ws, await ticket(client), **a)
        with connect(ws, await ticket(client), **{"cf-connecting-ip": "203.0.113.2"}):
            pass


async def test_broken_connection_does_not_stop_others(client, clock, ws):
    clock.set(c.now())
    await signed_in(client)
    mine, theirs = await add_orders(2, start=c.now(), duration_s=1000, tag="B")
    uid = await demo_id()
    with connect(ws, await ticket(client)) as good, connect(ws, await ticket(client)) as bad:
        good.send_json({"type": "subscribe", "orderId": mine})
        bad.send_json({"type": "subscribe", "orderId": theirs})
        until(good, lambda m: m["type"] == "tick")
        until(bad, lambda m: m["type"] == "tick")
        broken = next(x for x in realtime.users[uid] if theirs in map(str, x.orders))

        async def boom(_):
            raise RuntimeError("socket gone")

        broken.ws.send_text = boom
        for _ in range(20):
            assert until(good, lambda m: m["type"] == "tick")["orderId"] == mine
        assert broken not in realtime.users[uid] and len(realtime.users[uid]) == 1


def test_message_schemas_in_openapi():
    schemas = app.openapi()["components"]["schemas"]
    assert {"WsMessage", "WsTick", "WsEvent", "WsStage", "WsOrder", "WsDelivered", "WsSubscribe"} <= set(schemas)


async def test_ticket_racing_logout_is_200_or_401_never_500():
    """A logout that deletes the session between auth and the insert must give 401, not an FK violation (500)."""
    await seed(DEMO_PASS)
    codes = set()
    for _ in range(25):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            assert (await post(c, "/api/auth/login", {"email": DEMO_EMAIL, "password": DEMO_PASS})).status_code == 200
            rs = await asyncio.gather(*(c.post("/api/realtime/ticket") for _ in range(4)), post(c, "/api/auth/logout", {}))
            codes |= {r.status_code for r in rs[:-1]}
    assert codes <= {200, 401}, codes


async def test_address_change_tells_every_tab_of_the_user_once(client, clock, ws):
    from test_orders import BATTERY, a_shop, create_with, patch_address
    clock.set(c.now())
    await signed_in(client)
    shop = await a_shop()
    order = (await create_with(client, None, shop)).json()
    (beat,) = await add_orders(1, start=c.now(), duration_s=1000, tag="H")  # in flight: ticks mark time
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as eve:
        await post(eve, "/api/auth/register", {"name": "Eve", "email": "eve@gmail.com", "password": "password-1"})
        (eve_beat,) = await add_orders(1, start=c.now(), duration_s=1000, email="eve@gmail.com", tag="E")
        with (connect(ws, await ticket(client)) as tab1, connect(ws, await ticket(client)) as tab2,
              connect(ws, await ticket(eve)) as other):
            for conn, oid in ((tab1, beat), (tab2, beat), (other, eve_beat)):
                conn.send_json({"type": "subscribe", "orderId": oid})
                until(conn, lambda m: m["type"] == "tick")  # the first look is done: the order is in the snapshot
            assert (await patch_address(client, order["id"], BATTERY, 1)).status_code == 200
            got = {}
            for name, conn in (("tab1", tab1), ("tab2", tab2), ("other", other)):
                msgs = [conn.receive_json() for _ in range(40)]  # ~40 ticks after the change
                got[name] = [m for m in msgs if m["type"] == "order"]
    assert got["tab1"] == got["tab2"] == [{"type": "order", "orderId": order["id"], "status": "awaiting_payment"}]
    assert got["other"] == []


async def test_order_created_after_connecting_sends_no_order_message(client, clock, ws):
    from test_orders import a_shop, create_with
    clock.set(c.now())
    await signed_in(client)
    (beat,) = await add_orders(1, start=c.now(), duration_s=1000, tag="H")
    with connect(ws, await ticket(client)) as conn:
        conn.send_json({"type": "subscribe", "orderId": beat})
        until(conn, lambda m: m["type"] == "tick")
        await create_with(client, None, await a_shop())
        msgs = [conn.receive_json() for _ in range(40)]
    assert [m for m in msgs if m["type"] == "order"] == []


async def test_breakdown_tells_the_owner_once(client, clock, ws):
    """A moved order (a breakdown before takeoff) raises its version: the owner's tab gets one `order` message."""
    from test_fleet import breakdown, demo_with_waiting_order
    o, orders = await demo_with_waiting_order(client, clock)
    beat = next(x["id"] for x in orders if x["status"] == "in_progress")  # in flight: ticks mark time
    with connect(ws, await ticket(client)) as conn:
        conn.send_json({"type": "subscribe", "orderId": beat})
        until(conn, lambda m: m["type"] == "tick")  # the first look is done: the order is in the snapshot
        assert (await breakdown(client, o)).status_code == 200
        msgs = [conn.receive_json() for _ in range(40)]
    assert [m for m in msgs if m["type"] == "order"] == [{"type": "order", "orderId": o, "status": "in_progress"}]


def order_ids(msgs) -> list[str]:
    return [m["orderId"] for m in msgs if m["type"] == "order"]


async def test_first_tick_announces_every_order_to_a_new_connection_once(client, clock, ws):
    """#236: the first look is the baseline, so a change made just before it (here: before connecting, the same thing
    for the server) had no message. Every connection is told about each order once, on its own first tick."""
    clock.set(c.now())
    await signed_in(client)
    beat, oid = await add_orders(2, start=c.now(), duration_s=1000, tag="G")  # beat is in flight: ticks mark time
    async with session_factory() as s:
        await s.execute(update(Order).where(Order.tracking_number == "G0001").values(payment_status="cancelled"))
        await s.commit()
    with connect(ws, await ticket(client)) as tab1:
        tab1.send_json({"type": "subscribe", "orderId": beat})
        first = [tab1.receive_json() for _ in range(40)]
        ids = order_ids(first)
        assert {beat, oid} <= set(ids) and len(ids) == len(set(ids))
        assert next(m for m in first if m.get("orderId") == oid)["status"] == "cancelled"
        with connect(ws, await ticket(client)) as tab2:  # a later tab of the same user: greeted too, tab1 is not again
            tab2.send_json({"type": "subscribe", "orderId": beat})
            assert sorted(order_ids(tab2.receive_json() for _ in range(40))) == sorted(ids)
            assert order_ids(tab1.receive_json() for _ in range(80)) == []
