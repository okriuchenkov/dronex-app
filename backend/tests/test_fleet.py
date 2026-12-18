"""The drone fleet: every paid order gets a drone and a takeoff time at payment that nothing else moves (app/fleet.py)."""
import asyncio
import logging
import math
import subprocess
import sys
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select

from app import fleet, flight
from app.db import engine, session_factory
from app.fleet import first_slot
from app.models import Drone, Order, Shop, User
from app.seed import DEMO_EMAIL, seed_catalog
from app.settings import settings
from conftest import BACKEND
from test_auth import post
from test_demo import demo, from_ip
from test_me import CARD, delete_me, leftovers, register, send, user_id
from test_orders import WORTH, create_with, signed_in
from test_pay import NOW, pay, row
from test_payments import cancel, mine

HOLD = timedelta(seconds=flight.HOLD_S)
DAY = 24 * 3600
M = timedelta(minutes=1)


def test_first_slot():
    e = NOW
    assert first_slot([], e, 10 * M) == e  # no flights
    assert first_slot([(e - M, e + 5 * M)], e, 10 * M) == e + 5 * M  # busy now
    assert first_slot([(e + 15 * M, e + 20 * M), (e - M, e + 5 * M)], e, 10 * M) == e + 5 * M  # the gap fits exactly
    assert first_slot([(e - M, e + 5 * M), (e + 14 * M, e + 20 * M)], e, 10 * M) == e + 20 * M  # too short
    assert first_slot([(e - 20 * M, e - 5 * M)], e, 10 * M) == e  # free before `earliest`


def end(o: Order):
    """When the order's drone is free again: arrival plus the turnaround."""
    return o.departs_at + timedelta(seconds=o.duration_s + o.delay_s) + fleet.turnaround()


async def julia(client, clock, monkeypatch, size):
    """Julia (a registered user) signed in at NOW with a shared fleet of `size` drones; returns her card id."""
    monkeypatch.setattr(settings, "fleet_size", size)
    clock.set(NOW)
    await signed_in(client)
    return (await client.get("/api/cards")).json()[0]["id"]


async def new_orders(n, duration_s=600, email=DEMO_EMAIL):
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == email))
        shop = await s.scalar(select(Shop).where(Shop.name == "DXL"))
        os = [Order(user_id=uid, shop_id=shop.id, tracking_number=f"F{uuid.uuid4().hex[:10]}", address="a", lng=0,
                    lat=0, amount=22, taxes=2, discount=0, route=[[0, 0], [1, 1]], duration_s=duration_s)
              for _ in range(n)]
        s.add_all(os)
        await s.commit()
        return [str(o.id) for o in os]


def no_overlaps(paid: list[Order]):
    by_drone = {}
    for o in paid:
        by_drone.setdefault(o.drone_id, []).append(o)
    for flights in by_drone.values():
        flights.sort(key=lambda o: o.departs_at)
        for a, b in zip(flights, flights[1:]):
            assert end(a) <= b.departs_at, (a.departs_at, end(a), b.departs_at)


async def test_parallel_payments_never_share_a_drone(client, clock, monkeypatch):
    """10 payments at once on a fleet of 3: every order has a drone and a takeoff time, no drone flies twice at once."""
    card = await julia(client, clock, monkeypatch, 3)
    for _ in range(20):
        ids = await new_orders(10)
        rs = await asyncio.gather(*(pay(client, i, {"cardId": card}) for i in ids))
        assert [r.status_code for r in rs] == [200] * 10, [r.text for r in rs]
        paid = [await row(i) for i in ids]
        assert all(o.drone_id and o.departs_at >= clock.value + HOLD for o in paid)
        assert sum(o.departs_at == clock.value + HOLD for o in paid) == 3  # three free drones leave at once
        no_overlaps(paid)
        clock.advance(DAY)


async def test_two_payments_one_free_drone(client, clock, monkeypatch):
    card = await julia(client, clock, monkeypatch, 1)
    for _ in range(20):
        ids = await new_orders(2)
        rs = await asyncio.gather(*(pay(client, i, {"cardId": card}) for i in ids))
        assert [r.status_code for r in rs] == [200, 200] and {r.json()["drone"] for r in rs} == {"DX-01"}
        first, second = sorted([await row(i) for i in ids], key=lambda o: o.departs_at)
        assert first.departs_at == clock.value + HOLD and second.departs_at == end(first)
        clock.advance(DAY)


async def test_new_demo_account_waits_for_its_third_drone(client, clock):
    clock.set(NOW)
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    me = await demo(client)
    orders = (await client.get("/api/orders")).json()
    assert sorted(o["drone"] for o in orders if o["status"] == "in_progress") == ["DX-01", "DX-02"]
    assert {o["drone"] for o in orders if o["status"] != "in_progress"} == {None}
    shop, card = orders[0]["shopId"], (await client.get("/api/cards")).json()[0]["id"]
    a, b = [(await create_with(client, None, shop)).json()["id"] for _ in range(2)]

    r = await pay(client, a, {"cardId": card})
    assert r.status_code == 200 and r.json()["drone"] == "DX-03"
    first = await row(a)
    assert first.departs_at == NOW + HOLD
    clock.advance(60)
    r = await pay(client, b, {"cardId": card})
    assert r.status_code == 200 and r.json()["drone"] == "DX-03"
    second = await row(b)
    assert second.departs_at == end(first) > NOW + M + HOLD  # waits for DX-03 to come back
    assert (await row(a)).departs_at == first.departs_at  # a new order never moves another one
    track = (await client.get(f"/api/orders/{b}/tracking")).json()
    assert track["drone"] == "DX-03" and track["status"] == "in_progress"
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == me["email"]))
        owners = set(await s.scalars(select(Drone.user_id).join(Order, Order.drone_id == Drone.id)
                                     .where(Order.user_id == uid)))
    assert owners == {uid}  # only its own fleet


async def test_cancelling_a_waiting_order_frees_its_gap(client, clock, monkeypatch):
    """A waiting order can be cancelled with a full refund 2 minutes after payment (card); the other orders keep
    their times, and the next payment takes the gap."""
    card = await julia(client, clock, monkeypatch, 1)
    a, b, c = await new_orders(3)
    [d] = await new_orders(1, duration_s=60)
    for i in (a, b, c):
        assert (await pay(client, i, {"cardId": card})).status_code == 200
    before = {i: (await row(i)).departs_at for i in (a, b, c)}
    assert before[b] == end(await row(a)) and before[c] == end(await row(b))

    clock.advance(120)
    r = await cancel(client, b)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    refund = next(p for p in await mine(client) if p["orderId"] == b and p["kind"] == "refund")
    payment = next(p for p in await mine(client) if p["orderId"] == b and p["kind"] == "payment")
    assert refund["status"] == "success" and refund["amountUsd"] == payment["amountUsd"]
    assert {i: (await row(i)).departs_at for i in (a, c)} == {a: before[a], c: before[c]}

    assert (await pay(client, d, {"cardId": card})).status_code == 200
    assert (await row(d)).departs_at == before[b]
    assert {i: (await row(i)).departs_at for i in (a, c)} == {a: before[a], c: before[c]}


async def test_fleet_without_drones_still_pays(client, clock, monkeypatch, caplog):
    card = await julia(client, clock, monkeypatch, 0)
    [o] = await new_orders(1)
    with caplog.at_level(logging.WARNING, logger="app.fleet"):
        r = await pay(client, o, {"cardId": card})
    assert r.status_code == 200 and r.json()["drone"] is None
    db = await row(o)
    assert db.drone_id is None and db.departs_at == NOW + HOLD
    assert any("no drones" in rec.getMessage() for rec in caplog.records)


async def test_fleets_are_apart(client, clock, monkeypatch):
    """A demo account never takes a shared drone, even with none of its own (made before the fleet); a registered
    user never takes a demo account's drone."""
    card = await julia(client, clock, monkeypatch, 1)
    async with from_ip("10.9.1.1") as busy, from_ip("10.9.1.2") as old:
        await demo(busy)  # has DX-03 free
        me = await demo(old)
        async with session_factory() as s, s.begin():
            await s.execute(delete(Drone).where(Drone.user_id == select(User.id).where(User.email == me["email"])
                                                .scalar_subquery()))
        shop = (await old.get("/api/orders")).json()[0]["shopId"]
        o = (await create_with(old, None, shop)).json()["id"]
        r = await pay(old, o, {"cardId": (await old.get("/api/cards")).json()[0]["id"]})
        assert r.status_code == 200 and r.json()["drone"] is None and (await row(o)).departs_at == NOW + HOLD

    a, b = await new_orders(2)
    for i in (a, b):
        assert (await pay(client, i, {"cardId": card})).json()["drone"] == "DX-01"
    assert (await row(b)).departs_at == end(await row(a))  # waits for the shared drone
    async with session_factory() as s:
        assert (await s.get(Drone, (await row(b)).drone_id)).user_id is None


async def test_quote_says_how_long_until_takeoff(client, clock, monkeypatch):
    card = await julia(client, clock, monkeypatch, 1)
    shop = str((await row((await new_orders(1))[0])).shop_id)
    quote = lambda: post(client, "/api/orders/quote", {"shopId": shop, "address": WORTH})  # noqa: E731
    assert (await quote()).json()["takeoffInMinutes"] == 0  # a drone is free: the usual 30 s
    [a] = await new_orders(1)
    assert (await pay(client, a, {"cardId": card})).status_code == 200
    q = (await quote()).json()
    assert q["takeoffInMinutes"] == math.ceil((end(await row(a)) - NOW).total_seconds() / 60) > 1


async def test_catalog_adds_missing_drones_and_never_deletes(monkeypatch):
    for size, want in ((2, 2), (3, 3), (1, 3)):
        monkeypatch.setattr(settings, "fleet_size", size)
        async with session_factory() as s, s.begin():
            await seed_catalog(s)
        async with session_factory() as s:
            codes = sorted(await s.scalars(select(Drone.code).where(Drone.user_id.is_(None))))
        assert codes == [f"DX-{n:02}" for n in range(1, want + 1)]


async def test_delete_account_with_delivered_orders(client, clock, monkeypatch):
    monkeypatch.setattr(settings, "fleet_size", 1)
    clock.set(NOW)
    await register(client)
    uid = await user_id()
    card = (await send(client, "POST", "/api/cards", CARD)).json()["id"]
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    [o] = await new_orders(1, email="julia@gmail.com")
    assert (await pay(client, o, {"cardId": card})).json()["drone"] == "DX-01"
    clock.advance(DAY)
    assert (await delete_me(client)).status_code == 204
    assert not any((await leftovers(uid)).values())
    async with session_factory() as s:
        assert await s.scalar(select(Drone.code)) == "DX-01"  # the shared drone stays


async def test_migration_0014_with_flights_in_the_air(client, clock, monkeypatch):
    card = await julia(client, clock, monkeypatch, 2)
    ids = await new_orders(2)
    for i in ids:
        assert (await pay(client, i, {"cardId": card})).status_code == 200
    clock.advance(60)  # both in the air
    await engine.dispose()
    for step, to in (("downgrade", "0013"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    for i in ids:
        o = (await client.get(f"/api/orders/{i}")).json()
        assert (o["status"], o["drone"]) == ("in_progress", None)
    async with session_factory() as s, s.begin():
        await seed_catalog(s)  # production start: migrate, then the catalog with the fleet
    [c] = await new_orders(1)
    r = await pay(client, c, {"cardId": card})
    assert r.json()["drone"] == "DX-01" and (await row(c)).departs_at == clock.value + HOLD


async def test_demo_seeded_order_then_a_new_one_waits_minutes(client, clock):
    """The Home "Pay" button pays the seeded FD554385773PW first: it flies its route's real time, not 3 h, so the next
    order waits only minutes for DX-03."""
    clock.set(NOW)
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    await demo(client)
    fd = next(o for o in (await client.get("/api/orders")).json() if o["trackingNumber"].startswith("FD"))
    card = (await client.get("/api/cards")).json()[0]["id"]
    r = await pay(client, fd["id"], {"cardId": card})
    assert r.status_code == 200 and r.json()["drone"] == "DX-03"
    quote = (await post(client, "/api/orders/quote", {"shopId": fd["shopId"], "address": WORTH})).json()
    assert 0 < quote["takeoffInMinutes"] <= 15
    new = (await create_with(client, None, fd["shopId"])).json()["id"]
    assert (await pay(client, new, {"cardId": card})).json()["drone"] == "DX-03"
    assert (await row(new)).departs_at - NOW <= timedelta(minutes=15)


def repaired(at):
    return at + timedelta(seconds=fleet.REPAIR_S * settings.flight_scale)


def breakdown(client, order_id):
    return client.post(f"/api/orders/{order_id}/breakdown")


async def break_at(order_id):
    """fleet.break_down on the order's drone, in a session of its own (it works for any fleet, the shared one too)."""
    async with session_factory() as s:
        o = await s.get(Order, uuid.UUID(order_id))
        await fleet.break_down(s, o.drone)
        await s.commit()


async def out_until(drone_id):
    async with session_factory() as s:
        return (await s.get(Drone, drone_id)).unavailable_until


async def test_breakdown_moves_a_waiting_order_to_a_free_drone(client, clock, monkeypatch):
    """The waiting order keeps its takeoff time on a drone that is free; the flights in the air and the waiting
    order of another drone keep theirs."""
    card = await julia(client, clock, monkeypatch, 3)
    ids = await new_orders(5, duration_s=60)  # all land well before the broken drone's repair ends
    for i in ids:
        assert (await pay(client, i, {"cardId": card})).status_code == 200
    *first, d, e = ids  # d and e wait for two of the three drones
    drone = {i: (await row(i)).drone_id for i in ids}
    [p] = [i for i in first if drone[i] == drone[d]]
    [s_] = [i for i in first if drone[i] == drone[e]]
    [q] = [i for i in first if i not in (p, s_)]
    assert drone[d] != drone[e] and (await row(d)).departs_at == end(await row(p)) > clock.value + HOLD
    assert (await cancel(client, q)).status_code == 200  # q's drone is free from now on
    before = {i: await row(i) for i in ids}
    clock.advance(60)  # p and s_ are in the air, e still waits for s_'s drone
    await break_at(d)
    after = {i: await row(i) for i in ids}
    assert (after[d].drone_id, after[d].departs_at, after[d].version) == (
        before[q].drone_id, before[d].departs_at, before[d].version + 1)
    for i in (p, q, s_, e):
        assert (after[i].drone_id, after[i].departs_at, after[i].version) == (
            before[i].drone_id, before[i].departs_at, before[i].version)
    no_overlaps([o for o in after.values() if o.payment_status == "paid"])
    assert await out_until(drone[d]) == repaired(clock.value)


async def test_breakdown_ending_before_the_takeoff_keeps_the_order(client, clock, monkeypatch):
    """The repair ends before the waiting order leaves and a lower-code drone is free at that time too: the order
    stays on its drone with its time and version (no message)."""
    card = await julia(client, clock, monkeypatch, 2)
    async with session_factory() as s, s.begin():
        dx01 = await s.scalar(select(Drone).where(Drone.code == "DX-01", Drone.user_id.is_(None)))
        dx01.unavailable_until = NOW + timedelta(days=1)  # out of service: both orders take DX-02
    a, b = await new_orders(2)  # 10 min flights: b leaves after a lands, long after the 5 min repair
    for i in (a, b):
        assert (await pay(client, i, {"cardId": card})).json()["drone"] == "DX-02"
    async with session_factory() as s, s.begin():
        (await s.get(Drone, dx01.id)).unavailable_until = None  # back: free when b leaves
    clock.advance(60)
    before = await row(b)
    await break_at(b)
    after = await row(b)
    assert (after.drone_id, after.departs_at, after.version) == (before.drone_id, before.departs_at, before.version)


async def test_breakdown_with_no_free_drone_waits_for_the_repair(client, clock, monkeypatch):
    """Both waiting orders of the only drone move, in their old order, without overlapping; the tracking shows it."""
    card = await julia(client, clock, monkeypatch, 1)
    a, b = await new_orders(2)
    for i in (a, b):
        assert (await pay(client, i, {"cardId": card})).status_code == 200
    old = {i: await row(i) for i in (a, b)}
    await break_at(a)
    new = {i: await row(i) for i in (a, b)}
    assert new[a].departs_at == repaired(NOW) > old[a].departs_at
    assert new[b].departs_at == end(new[a]) > old[b].departs_at
    assert [new[i].version for i in (a, b)] == [old[i].version + 1 for i in (a, b)]
    no_overlaps(list(new.values()))
    track = (await client.get(f"/api/orders/{a}/tracking")).json()
    assert datetime.fromisoformat(track["departsAt"]) == repaired(NOW) and track["drone"] == "DX-01"


async def demo_with_waiting_order(client, clock):
    """A new demo account at NOW with one new order paid: it waits on DX-03 (DX-01 and DX-02 are in the air)."""
    clock.set(NOW)
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    await demo(client)
    orders = (await client.get("/api/orders")).json()
    card = (await client.get("/api/cards")).json()[0]["id"]
    o = (await create_with(client, None, orders[0]["shopId"])).json()["id"]
    assert (await pay(client, o, {"cardId": card})).json()["drone"] == "DX-03"
    return o, orders


async def test_breakdown_endpoint(client, clock):
    o, orders = await demo_with_waiting_order(client, clock)
    r = await breakdown(client, o)
    assert r.status_code == 200, r.text
    assert (r.json()["drone"], datetime.fromisoformat(r.json()["departsAt"])) == ("DX-03", repaired(NOW))
    assert r.json()["status"] == "in_progress"
    assert (await client.get(f"/api/orders/{o}/tracking")).json()["departsAt"] == r.json()["departsAt"]

    in_air = next(x["id"] for x in orders if x["status"] == "in_progress")
    unpaid = next(x["id"] for x in orders if x["status"] == "awaiting_payment")
    no_drone = next(x["id"] for x in orders if x["status"] == "delivered")
    for i in (in_air, unpaid, no_drone):
        assert (await breakdown(client, i)).status_code == 409
    assert await out_until((await row(in_air)).drone_id) is None  # a 409 breaks nothing
    clock.set(repaired(NOW))  # o took off
    assert (await breakdown(client, o)).status_code == 409

    async with from_ip("10.9.3.1") as other:
        await demo(other)
        assert (await breakdown(other, o)).status_code == 404  # another demo account's order
    async with from_ip("10.9.3.2") as registered:
        await signed_in(registered)
        mine = (await registered.get("/api/orders")).json()[0]["id"]
        r = await breakdown(registered, mine)
        assert r.status_code == 403 and r.json()["code"] == "demo_only"

    clock.advance(4 * 3600)  # all three are back: a breakdown moves the order to another drone, same takeoff
    x = (await create_with(client, None, orders[0]["shopId"])).json()["id"]
    paid = (await pay(client, x, {"cardId": (await client.get("/api/cards")).json()[0]["id"]})).json()
    r = (await breakdown(client, x)).json()
    assert (paid["drone"], r["drone"]) == ("DX-01", "DX-02")
    assert datetime.fromisoformat(r["departsAt"]) == clock.value + HOLD


async def test_breakdown_endpoint_keeps_an_order_that_leaves_after_the_repair(client, clock, monkeypatch):
    """b waits for DX-03 to land o, which is after a short repair ends: 200, same drone and time, and the drone is out."""
    monkeypatch.setattr(fleet, "REPAIR_S", 60)
    o, orders = await demo_with_waiting_order(client, clock)  # o: DX-03, leaves at NOW + HOLD
    card = (await client.get("/api/cards")).json()[0]["id"]
    b = (await create_with(client, None, orders[0]["shopId"])).json()["id"]
    paid = (await pay(client, b, {"cardId": card})).json()
    clock.advance(60)  # o is in the air
    before = await row(b)
    assert before.departs_at > repaired(clock.value)  # the repair ends before b leaves
    r = await breakdown(client, b)
    assert r.status_code == 200, r.text
    assert (r.json()["drone"], datetime.fromisoformat(r.json()["departsAt"])) == (paid["drone"], before.departs_at)
    assert (await row(b)).version == before.version
    assert await out_until(before.drone_id) == repaired(clock.value)


async def later(seconds, req):
    await asyncio.sleep(seconds)
    return await req


async def test_breakdown_racing_cancel(client, clock):
    """Review Focus 4: a cancel and a breakdown at once on one waiting order. The cancel always wins its refund (a
    breakdown only delays), exactly one; a move, if any, came before the cancel and the cancel saw it: a cancelled
    order is never moved. One of the two starts 0-16 ms later, in turn, so all orders happen: the breakdown answers
    409 and changes nothing when the cancel was first."""
    o, orders = await demo_with_waiting_order(client, clock)
    card = (await client.get("/api/cards")).json()[0]["id"]
    for run in range(25):
        if run:
            clock.advance(3600)
            o = (await create_with(client, None, orders[0]["shopId"])).json()["id"]
            assert (await pay(client, o, {"cardId": card})).status_code == 200
        before, out = await row(o), await out_until((await row(o)).drone_id)
        wait = (run % 5 * 0.004, 0) if run % 2 else (0, run % 5 * 0.004)
        c, b = await asyncio.gather(later(wait[0], cancel(client, o)), later(wait[1], breakdown(client, o)))
        after = await row(o)
        refunds = [p for p in await mine(client) if p["orderId"] == o and p["kind"] == "refund"]
        assert c.status_code == 200 and after.payment_status == "cancelled" and len(refunds) == 1, c.text
        assert b.status_code in (200, 409), b.text
        assert c.json()["version"] == after.version  # the cancel acted on the final order
        moved = after.version == before.version + 1
        assert moved or (after.version, after.departs_at) == (before.version, before.departs_at)
        assert (b.status_code == 200) == moved
        if b.status_code == 409:
            assert await out_until(before.drone_id) == out  # the drone stays in service
