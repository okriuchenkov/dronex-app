"""Live flights over WebSocket. The browser comes straight to the API (not through the Next proxy) with a one-time ticket;
connections live in this process's memory (one API instance, see the M4 spec), one task broadcasts to all of them."""
import asyncio
import logging
import uuid
from collections import Counter, defaultdict
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import FastAPI, WebSocket
from pydantic import ConfigDict, Field, RootModel
from sqlalchemy import or_, select, update

from app import clock, flight, orders
from app.auth import hash_token
from app.db import session_factory
from app.limits import ip_key
from app.models import AuthSession, Order, RealtimeTicket
from app.schemas import Api

log = logging.getLogger(__name__)
TICK = 1.0  # seconds between broadcasts: one DB query per tick for all connected users
TICKET_TTL = timedelta(seconds=30)
PER_USER, PER_IP, MAX_SUBS = 5, 20, 20  # open connections; subscriptions per connection (oldest dropped)
SEND_TIMEOUT = 2.0  # a client that does not take a message this long is dropped
RECENT = timedelta(minutes=1)  # delivered orders stay in the query this long: a delivery is not missed between ticks


class _Msg(Api):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)  # `type` is always there


class WsEventInfo(Api):
    at: datetime
    kind: Literal["wind", "hold"]
    delay_s: int


class WsTick(_Msg):  # once a second for every subscribed order in flight
    type: Literal["tick"] = "tick"
    order_id: str
    position: tuple[float, float]
    progress: float
    stage: flight.Stage
    eta: datetime


class WsEvent(_Msg):  # the moment a wind/hold happens, with the ETA it pushed back
    type: Literal["event"] = "event"
    order_id: str
    event: WsEventInfo
    eta: datetime


class WsStage(_Msg):
    type: Literal["stage"] = "stage"
    order_id: str
    stage: flight.Stage
    at: datetime


class WsOrder(_Msg):  # payment_status or version (the address) changed: to every tab of the user; and see `hello` in tick()
    type: Literal["order"] = "order"
    order_id: str
    status: orders.Status


class WsDelivered(_Msg):  # to every tab of the user, subscribed or not
    type: Literal["delivered"] = "delivered"
    order_id: str
    tracking_number: str


class WsMessage(RootModel):
    root: Annotated[WsTick | WsEvent | WsStage | WsOrder | WsDelivered, Field(discriminator="type")]


class WsSubscribe(Api):  # the only message a client sends
    type: Literal["subscribe"]
    order_id: uuid.UUID


@dataclass(eq=False)
class Conn:
    ws: WebSocket
    user_id: uuid.UUID
    session_id: uuid.UUID  # the session the ticket came from: gone (logout, reset, ...) = connection closed
    ip: str
    orders: dict[uuid.UUID, None] = field(default_factory=dict)  # subscriptions, oldest first
    greeted: bool = False  # got its first-tick `order` messages


users: dict[uuid.UUID, set[Conn]] = defaultdict(set)
ips: Counter[str] = Counter()
_seen: dict[uuid.UUID, dict[uuid.UUID, tuple]] = {}  # user → order → (payment_status, stage, events so far, version)


def ws_ip(ws: WebSocket) -> str:
    """The visitor's address for the per-IP cap, only on /ws (every other path trusts X-Client-IP from the proxy only).
    /ws comes straight through Render's edge; Render's DDoS protection is Cloudflare (render.com/docs/custom-domains),
    which sets CF-Connecting-IP to the connecting client (developers.cloudflare.com/fundamentals/reference/http-headers).
    Then X-Forwarded-For, then the socket. A forged value only dodges this cap: each connection still needs a ticket
    from a signed-in session, and PER_USER holds."""
    h = ws.headers
    ip = h.get("cf-connecting-ip") or h.get("x-forwarded-for", "").split(",")[0].strip()
    return ip_key(ip or (ws.client.host if ws.client else ""))


async def redeem(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """(user, session) of the ticket, once: a single UPDATE, so two tabs racing with one ticket cannot both get it."""
    now = clock.now()
    async with session_factory() as db:
        row = (await db.execute(update(RealtimeTicket).where(
            RealtimeTicket.token_hash == hash_token(token), RealtimeTicket.used_at.is_(None),
            RealtimeTicket.expires_at > now).values(used_at=now).returning(
            RealtimeTicket.user_id, RealtimeTicket.session_id))).first()
        await db.commit()
    return tuple(row) if row else None


def add(conn: Conn) -> bool:
    """Register unless a cap is reached (no await inside: check and add are one step)."""
    if len(users[conn.user_id]) >= PER_USER or ips[conn.ip] >= PER_IP:
        if not users[conn.user_id]:
            del users[conn.user_id]
        return False
    users[conn.user_id].add(conn)
    ips[conn.ip] += 1
    return True


def drop(conn: Conn) -> None:
    conns = users.get(conn.user_id)
    if not conns or conn not in conns:
        return
    conns.discard(conn)
    ips[conn.ip] -= 1
    if not ips[conn.ip]:
        del ips[conn.ip]
    if not conns:
        del users[conn.user_id]
        _seen.pop(conn.user_id, None)


def subscribe(conn: Conn, text: str | None) -> None:
    """Remember the order id; whose order it is the broadcast decides (it only sends the user's own orders)."""
    try:
        oid = WsSubscribe.model_validate_json(text or "").order_id
    except ValueError:  # pydantic's ValidationError included: anything else is ignored
        return
    conn.orders.pop(oid, None)
    conn.orders[oid] = None
    if len(conn.orders) > MAX_SUBS:
        del conn.orders[next(iter(conn.orders))]


def _messages(o: Order, old: tuple | None, now: datetime) -> tuple[tuple, list[_Msg], list[_Msg]]:
    """(new snapshot, messages for every tab of the user, messages for tabs subscribed to the order).
    `old` None = first look after connecting: nothing has "changed" yet."""
    st = flight.state(o, now) if o.payment_status == "paid" else None
    snap = (o.payment_status, st and st.stage, len(st.events) if st else 0, o.version)
    oid, to_all, subs = str(o.id), [], []
    if old and (old[0] != snap[0] or old[3] != snap[3]):
        to_all.append(WsOrder(order_id=oid, status=orders.status(o, now)))
    if st:
        if old and old[1] != st.stage:
            subs.append(WsStage(order_id=oid, stage=st.stage, at=st.stages[-1]["at"]))
        for e in st.events[old[2]:] if old else []:
            subs.append(WsEvent(order_id=oid, event=WsEventInfo(at=e["at"], kind=e["kind"], delay_s=e["delayS"]),
                                eta=st.eta))
        if st.stage != "delivered":
            subs.append(WsTick(order_id=oid, position=st.position, progress=st.progress, stage=st.stage, eta=st.eta))
        elif old and old[1] != "delivered":
            to_all.append(WsDelivered(order_id=oid, tracking_number=o.tracking_number))
    return snap, to_all, subs


async def _send_all(conn: Conn, msgs: list[_Msg]) -> None:
    for m in msgs:
        await conn.ws.send_text(m.model_dump_json(by_alias=True))


async def _send(conn: Conn, msgs: list[_Msg]) -> None:
    try:  # one timeout for the whole batch: a slow reader cannot stretch the tick
        await asyncio.wait_for(_send_all(conn, msgs), SEND_TIMEOUT)
    except Exception:  # a dead or stuck socket: drop it, the others go on
        await close(conn, 1011)


async def close(conn: Conn, code: int) -> None:
    drop(conn)
    with suppress(Exception):
        await asyncio.wait_for(conn.ws.close(code), SEND_TIMEOUT)


async def tick() -> None:
    # Taken before the queries: a user who connects meanwhile waits for the next tick (else his first look would be
    # an empty list and every existing order would "change" on the tick after).
    uids = list(users)
    if not uids:
        return
    now = clock.now()
    async with session_factory() as db:
        live = set(await db.scalars(select(AuthSession.id).where(
            AuthSession.user_id.in_(uids), AuthSession.expires_at > now)))
        rows = (await db.scalars(select(Order).where(
            Order.user_id.in_(uids),
            or_(orders.delivered_at.is_(None), orders.delivered_at > now - RECENT)))).all()
    # The session behind a connection is gone (logout, password reset, e-mail change, user deleted): close it.
    await asyncio.gather(*(close(c, 1008) for uid in uids for c in list(users.get(uid, ())) if c.session_id not in live))
    by_user = defaultdict(list)
    for o in rows:
        by_user[o.user_id].append(o)
    sends = []
    for uid in uids:
        if not (conns := users.get(uid)):
            continue
        first, seen = uid not in _seen, _seen.get(uid, {})
        snaps, to_all, subs = {}, [], defaultdict(list)
        for o in by_user[uid]:
            # an order first seen after connecting was unpaid a moment ago (it was created after the last tick)
            old = None if first else seen.get(o.id, ("unpaid", None, 0, o.version))
            snaps[o.id], all_msgs, subs[o.id] = _messages(o, old, now)
            to_all += all_msgs
        _seen[uid] = snaps
        # A connection's first tick: one `order` per order, so a change made between the page's last request and this
        # look (which diffs against nothing, or against a snapshot older than the tab) is fetched by the client anyway.
        hello = [WsOrder(order_id=str(o.id), status=orders.status(o, now)) for o in by_user[uid]]
        rest = [m for m in to_all if not isinstance(m, WsOrder)]  # the greeting already names every order
        for conn in list(conns):
            msgs = (to_all if conn.greeted else hello + rest) + [m for oid in conn.orders for m in subs.get(oid, [])]
            conn.greeted = True
            if msgs:
                sends.append(_send(conn, msgs))
    await asyncio.gather(*sends)


async def run() -> None:
    """The broadcast task (lifespan): one per process."""
    while True:
        await asyncio.sleep(TICK)
        try:
            await tick()
        except Exception:
            log.exception("realtime tick failed")


def add_schemas(app: FastAPI) -> None:
    """WebSocket messages are not in FastAPI's OpenAPI: add their schemas, so `npm run gen:api` types them."""
    base = app.openapi

    def openapi():
        if not app.openapi_schema:
            schema = base()
            ref = "#/components/schemas/{model}"
            msg = WsMessage.model_json_schema(ref_template=ref, mode="serialization")
            sub = WsSubscribe.model_json_schema(ref_template=ref)
            defs = {**msg.pop("$defs"), **sub.pop("$defs", {}), "WsMessage": msg, "WsSubscribe": sub}
            schema.setdefault("components", {}).setdefault("schemas", {}).update(defs)
        return app.openapi_schema

    app.openapi = openapi
