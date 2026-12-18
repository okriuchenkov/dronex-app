"""The assistant's tools called directly, with a Deps on the data of demo accounts."""
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from sqlalchemy import select, text

from app import assistant_tools as tools
from app import clock as clock_module
from app.assistant import Deps, zone
from app.db import session_factory
from app.models import Order, User
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: autouse fixture)

T0 = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
NOT_FOUND = {"error": "Order not found"}


@asynccontextmanager
async def ctx(email, tz="UTC"):
    """A RunContext stand-in: the tools read only ctx.deps."""
    async with session_factory() as db:
        uid = await db.scalar(select(User.id).where(User.email == email))
        yield SimpleNamespace(deps=Deps(db=db, user_id=uid, now=clock_module.now(), tz=ZoneInfo(tz)))


async def own_orders(email) -> list[Order]:
    async with session_factory() as s:
        return list(await s.scalars(select(Order).join(User).where(User.email == email)))


def by_prefix(orders, prefix) -> Order:
    return next(o for o in orders if o.tracking_number.startswith(prefix))


def clock_time(t: datetime, tz="UTC") -> str:
    t = t.astimezone(ZoneInfo(tz))
    return f"{t.hour % 12 or 12}:{t:%M %p}"


async def test_list_orders_own_only(client):
    a = await demo(client)
    async with from_ip("10.9.0.2") as other:
        b = await demo(other)
    theirs = {str(o.id) for o in await own_orders(b["email"])}
    async with ctx(a["email"]) as c:
        listed = (await tools.list_orders(c))["orders"]
        assert len(listed) == 20 and not {o["id"] for o in listed} & theirs  # 24 orders, capped
        assert [o["status"] for o in listed[:3]] == ["in_progress", "in_progress", "awaiting_payment"]  # newest first
        assert set(listed[0]) == {"id", "trackingNumber", "shop", "status", "eta", "amount"}
        flying = (await tools.list_orders(c, "in_progress"))["orders"]
        assert len(flying) == 2 and all(o["eta"]["time"] for o in flying)
        assert c.deps.seen_orders == {uuid.UUID(o["id"]) for o in listed}


async def test_tracking_with_delay(client, clock):
    clock.set(T0)
    me = await demo(client)
    o = by_prefix(await own_orders(me["email"]), "FG")
    planned = o.departs_at + timedelta(seconds=o.duration_s)
    async with ctx(me["email"]) as c:
        r = await tools.get_order_tracking(c, o.tracking_number.lower())  # case-insensitive
    assert r["id"] == str(o.id) and r["status"] == "in_progress" and r["stage"] == "sent"
    assert [(d["kind"], d["addedSeconds"]) for d in r["delays"]] == [("wind", 90)]
    assert r["plannedEta"]["time"] == clock_time(planned) and r["eta"]["time"] == clock_time(planned + timedelta(seconds=90))
    assert r["minutesLeft"] == 177 and r["progressPercent"] == 2 and r["drone"] == "DX-01"


async def test_tracking_on_time(client, clock):
    clock.set(T0)
    me = await demo(client)
    o = by_prefix(await own_orders(me["email"]), "GF")  # its drawn events lie past 10% of the way: none yet
    async with ctx(me["email"]) as c:
        r = await tools.get_order_tracking(c, str(o.id))
        assert r["delays"] == [] and r["eta"] == r["plannedEta"]
        unpaid = await tools.get_order_tracking(c, by_prefix(await own_orders(me["email"]), "FD").tracking_number)
    assert unpaid["status"] == "awaiting_payment" and "eta" not in unpaid


async def test_foreign_order_not_found(client):
    me = await demo(client)
    async with from_ip("10.9.0.3") as other:
        b = await demo(other)
    foreign = by_prefix(await own_orders(b["email"]), "FG")
    async with ctx(me["email"]) as c:
        for ref in (foreign.tracking_number, str(foreign.id), "HS000", "not an id"):
            assert await tools.get_order_tracking(c, ref) == NOT_FOUND, ref
            assert await tools.get_order_payments(c, ref) == NOT_FOUND
            assert await tools.cancellation_status(c, ref) == NOT_FOUND
        assert c.deps.seen_orders == set()


async def test_cancellation_window(client, clock):
    clock.set(T0)
    me = await demo(client)
    o = by_prefix(await own_orders(me["email"]), "FD")
    async with ctx(me["email"]) as c:
        assert await tools.cancellation_status(c, o.tracking_number) == {
            "canCancel": False, "secondsLeft": None, "reason": "not_paid"}
    card = (await client.get("/api/cards")).json()[0]["id"]
    assert (await client.post(f"/api/orders/{o.id}/pay", json={"cardId": card})).status_code == 200
    clock.advance(10)
    async with ctx(me["email"]) as c:
        assert await tools.cancellation_status(c, o.tracking_number) == {
            "canCancel": True, "secondsLeft": 20, "reason": None}
    clock.advance(21)
    async with ctx(me["email"]) as c:
        assert (await tools.cancellation_status(c, o.tracking_number))["reason"] == "departed"
        delivered = next(x for x in (await tools.list_orders(c, "delivered"))["orders"])
        assert (await tools.cancellation_status(c, delivered["id"]))["reason"] == "delivered"


async def test_cancelled_order(client, clock):
    clock.set(T0)
    me = await demo(client)
    o = by_prefix(await own_orders(me["email"]), "FD")
    card = (await client.get("/api/cards")).json()[0]["id"]
    await client.post(f"/api/orders/{o.id}/pay", json={"cardId": card})
    assert (await client.post(f"/api/orders/{o.id}/cancel")).status_code == 200
    async with ctx(me["email"]) as c:
        assert (await tools.cancellation_status(c, o.tracking_number))["reason"] == "cancelled"
        pays = (await tools.get_order_payments(c, o.tracking_number))["payments"]
    assert [(p["kind"], p["provider"], p["status"]) for p in pays] == [
        ("payment", "demo_card", "reversed"), ("refund", "demo_card", "success")]
    assert pays[0]["amount"] == 24.84 and pays[0]["at"]["time"] == "12:00 PM"


async def test_times_in_zone(client, clock):
    clock.set(T0)
    me = await demo(client)
    o = by_prefix(await own_orders(me["email"]), "FG")
    async with ctx(me["email"]) as c:
        utc = await tools.get_order_tracking(c, o.tracking_number)
    async with ctx(me["email"], "Europe/Kyiv") as c:
        kyiv = await tools.get_order_tracking(c, o.tracking_number)
    assert utc["eta"]["time"] == "2:57 PM" and kyiv["eta"]["time"] == "4:57 PM"  # UTC+2 in December
    assert utc["eta"]["relative"] == kyiv["eta"]["relative"] == "in 2 h 57 min"
    assert utc["delays"][0]["at"]["relative"] == "3 min ago"  # 2 min 42 s
    for bad in ("Mars/Phobos", "../etc/passwd", "", None, "UTC/"):
        assert zone(bad) == ZoneInfo("UTC"), bad
    assert zone("Europe/Kyiv") == ZoneInfo("Europe/Kyiv")


async def test_promos(client):
    me = await demo(client)
    async with ctx(me["email"]) as c:
        promos = (await tools.list_promos(c))["promos"]
    assert len(promos) == 3 and {"shop": "DXL", "title": "-5% on delivery", "discountPercent": 5,
                                 "used": False} in promos


async def test_tools_do_not_write(client):
    me = await demo(client)
    async with ctx(me["email"]) as c:
        await c.deps.db.execute(text("SET TRANSACTION READ ONLY"))
        flying = (await tools.list_orders(c, "in_progress"))["orders"][0]["trackingNumber"]
        await tools.list_orders(c)
        await tools.list_promos(c)
        for tool in (tools.get_order_tracking, tools.get_order_payments, tools.cancellation_status):
            await tool(c, flying)
        assert not (c.deps.db.new or c.deps.db.dirty or c.deps.db.deleted)
        await c.deps.db.commit()  # a pending write would fail here in the read-only transaction


def test_legacy_zone_names_without_system_data():
    """Like the slim Docker image, which has no system zone files: the `tzdata` package must resolve old names
    (Chrome still sends Europe/Kiev)."""
    import zoneinfo
    zoneinfo.reset_tzpath(to=[])
    ZoneInfo.clear_cache()
    try:
        for name in ("Europe/Kiev", "Asia/Calcutta", "Europe/Kyiv"):
            assert zone(name).key == name, name
    finally:
        zoneinfo.reset_tzpath()
        ZoneInfo.clear_cache()
