import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app import flight, orders
from app.db import engine, session_factory
from app.models import Order
from test_auth import post
from test_orders import WORTH, a_shop, signed_in

T0 = datetime(2026, 12, 16, 12, tzinfo=UTC)
DEP = T0 + timedelta(seconds=flight.HOLD_S)
HOLD_WIND = [{"at": 0.2, "kind": "hold", "delayS": 60}, {"at": 0.6, "kind": "wind", "delayS": 90}]


def s(n):
    return timedelta(seconds=n)


def flying(events, duration_s=1000):
    """An order paid at T0 along a straight route, with these events instead of its drawn plan."""
    o = SimpleNamespace(id=uuid.uuid4(), route=[[0.0, 0.0], [10.0, 0.0]], duration_s=duration_s)
    flight.start(o, T0)
    o.events, o.delay_s = events, sum(e["delayS"] for e in events)
    return o


def close(a: datetime, b: datetime) -> bool:
    return abs(a - b) < timedelta(milliseconds=1)


def test_plan_is_deterministic_and_bounded():
    oid = uuid.uuid4()
    assert flight.plan(oid, 600) == flight.plan(oid, 600)
    counts = []
    for i in range(1000):
        delay, events = flight.plan(uuid.UUID(int=i), 600)
        assert len(events) <= 2 and delay == sum(e["delayS"] for e in events) <= 300
        assert all(30 <= e["delayS"] <= 120 and e["kind"] in ("wind", "hold") and 0 < e["at"] < 1 for e in events)
        assert [e["at"] for e in events] == sorted(e["at"] for e in events)
        counts.append(len(events))
    assert set(counts) == {0, 1, 2} and 0.7 <= sum(counts) / len(counts) <= 1.3
    assert flight.plan(oid, 59) == (0, [])  # no room for a 30 s event in half of a short flight


def test_accepted_until_departure():
    o = flying([])
    assert (o.paid_at, o.departs_at, o.payment_status) == (T0, DEP, "paid")
    st = flight.state(o, T0 + s(29))
    assert st.stage == "accepted" and st.progress == 0 and st.position == (0.0, 0.0)
    assert [x["stage"] for x in st.stages] == ["accepted"] and st.stages[0]["at"] == T0 and st.eta == DEP + s(1000)
    st = flight.state(o, T0 + s(31))
    assert st.stage == "sent" and st.progress > 0 and st.stages[-1] == {"stage": "sent", "at": DEP}


def test_eta_grows_only_when_event_happens():
    o = flying(HOLD_WIND)
    base = DEP + s(1000)
    assert flight.state(o, DEP + s(199)).eta == base and flight.state(o, DEP + s(199)).events == []
    st = flight.state(o, DEP + s(200))  # hold at 20 %: reached at 200 s
    assert st.eta == base + s(60) and st.events == [{"at": DEP + s(200), "kind": "hold", "delayS": 60}]
    assert flight.state(o, DEP + s(659)).eta == base + s(60)  # wind at 60 %: 600 s + the 60 s hold
    st = flight.state(o, DEP + s(660))
    assert st.eta == base + s(150) and [e["kind"] for e in st.events] == ["hold", "wind"]
    etas = [flight.state(o, T0 + s(i)).eta for i in range(30 + 1150 + 5)]
    assert all(a <= b for a, b in zip(etas, etas[1:])) and len(set(etas)) == 3


def test_hold_stops_and_wind_slows():
    o = flying(HOLD_WIND)
    held = {flight.state(o, DEP + s(t)).position for t in range(200, 261)}
    assert held == {(2.0, 0.0)} and flight.state(o, DEP + s(262)).progress > 0.2
    # the wind span (5 % of the way) takes 50 s + 90 s instead of 50 s
    at = lambda t: flight.state(o, DEP + s(t)).progress  # noqa: E731
    assert abs(at(660) - 0.6) < 1e-6 and abs(at(730) - 0.625) < 1e-6 and abs(at(800) - 0.65) < 1e-6
    calm = flying([])
    assert abs(flight.state(calm, DEP + s(650)).progress - 0.65) < 1e-6


def test_delivered_at_end_including_delays():
    o = flying(HOLD_WIND)
    end = DEP + s(1000 + 150)
    before = flight.state(o, end - s(1))
    assert before.stage == "arriving" and before.progress < 1 and orders.status(o, end - s(1)) == "in_progress"
    st = flight.state(o, end)
    assert st.stage == "delivered" and st.progress == 1 and st.position == (10.0, 0.0) and st.eta == end
    assert orders.status(o, end) == "delivered"
    assert [x["stage"] for x in st.stages] == ["accepted", "sent", "arriving", "delivered"]
    assert st.stages[-1]["at"] == end and close(st.stages[2]["at"], DEP + s(850))  # 70 %: 50 s after the wind


async def test_state_survives_reload(client, clock):
    clock.set(T0)
    await signed_in(client)
    oid = uuid.UUID((await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})).json()["id"])
    async with session_factory() as db:
        o = await db.get(Order, oid)
        flight.start(o, T0)
        o.events, o.delay_s = [{"at": 0.3, "kind": "wind", "delayS": 45}], 45
        await db.commit()
        mid = DEP + s(o.duration_s * 0.5 + 45)  # past the wind
        before = flight.state(o, mid)
    await engine.dispose()  # the API restarts: no connection, no object survives
    async with session_factory() as db:
        after = flight.state(await db.get(Order, oid), mid)
    assert after == before and len(before.events) == 1 and before.eta == DEP + s(o.duration_s + 45)


async def test_delivered_at_sql_matches_python(client, clock):
    clock.set(T0)
    await signed_in(client)
    ids = [(await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})).json() for _ in range(3)]
    paid, cancelled, unpaid = (uuid.UUID(o["id"]) for o in ids)
    async with session_factory() as db:
        o = await db.get(Order, paid)
        flight.start(o, T0)
        o.events, o.delay_s = [{"at": 0.5, "kind": "hold", "delayS": 40}], 40
        c = await db.get(Order, cancelled)
        flight.start(c, T0)
        c.payment_status = "cancelled"
        await db.commit()
    end = DEP + s(o.duration_s + 40)
    for now in (end - s(1), end, end + s(3600)):
        clock.set(now)
        delivered = flight.state(o, now).stage == "delivered"
        notices = {n["orderId"]: n for n in (await client.get("/api/notices")).json()}
        history = [x["id"] for x in (await client.get("/api/history", params={"limit": 50})).json()["items"]]
        assert (str(paid) in notices) == (str(paid) in history) == delivered == (now >= end)
        if delivered:
            assert datetime.fromisoformat(notices[str(paid)]["createdAt"]) == end
        assert not {str(cancelled), str(unpaid)} & (set(notices) | set(history))


async def test_tracking_endpoint_shape(client, clock):
    clock.set(T0)
    await signed_in(client)
    oid = (await post(client, "/api/orders", {"shopId": await a_shop(), "address": WORTH})).json()["id"]
    r = await client.get(f"/api/orders/{oid}/tracking")
    assert r.status_code == 409 and r.json()["message"] == "Order is not paid yet"

    card = (await client.get("/api/cards")).json()[0]["id"]
    assert (await post(client, f"/api/orders/{oid}/pay", {"cardId": card})).status_code == 200
    async with session_factory() as db:
        o = await db.get(Order, uuid.UUID(oid))
    assert (o.payment_status, o.paid_at, o.departs_at) == ("paid", T0, DEP)
    assert (o.delay_s, o.events) == flight.plan(o.id, o.duration_s)

    t = (await client.get(f"/api/orders/{oid}/tracking")).json()
    assert set(t) == {"orderId", "route", "position", "progress", "stage", "stages", "events", "eta", "departsAt", "drone",
                      "status"}
    assert (t["orderId"], t["stage"], t["status"], t["progress"], t["events"]) == (oid, "accepted", "in_progress", 0, [])
    assert t["position"] == t["route"][0] and datetime.fromisoformat(t["departsAt"]) == DEP and t["drone"] == "DX-01"
    assert datetime.fromisoformat(t["eta"]) == DEP + s(o.duration_s)

    end = DEP + s(o.duration_s + o.delay_s)
    clock.set(end)
    t = (await client.get(f"/api/orders/{oid}/tracking")).json()
    assert (t["stage"], t["status"], t["progress"], t["position"]) == ("delivered", "delivered", 1, t["route"][-1])
    assert len(t["events"]) == len(o.events) and datetime.fromisoformat(t["eta"]) == end
    assert [x["stage"] for x in t["stages"]] == ["accepted", "sent", "arriving", "delivered"]
