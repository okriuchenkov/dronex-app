import asyncio
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select

from app import flight
from app.db import engine, session_factory
from app.models import Order, Payment, User
from app.seed import seed_catalog
from conftest import BACKEND
from test_cards import register
from helpers import delivery_only_order
from test_pay import NO_ID, NOW, pay, promo_id, row, setup

DEP = NOW + timedelta(seconds=flight.HOLD_S)


def cancel(client, order_id):
    return client.post(f"/api/orders/{order_id}/cancel")


async def paid(client, clock, promo=False):
    """Julia's unpaid order paid with her first card at NOW."""
    order_id, card = await setup(client, clock)
    body = {"method": "card", "cardId": card} | ({"promoId": await promo_id()} if promo else {})
    r = await pay(client, order_id, body)
    assert r.status_code == 200, r.text
    return order_id


async def mine(client, provider=None):
    return [p for p in (await client.get("/api/payments")).json() if provider in (None, p["provider"])]


async def test_requires_login(client):
    assert (await client.get("/api/payments")).status_code == 401
    assert (await cancel(client, NO_ID)).status_code == 401


async def test_card_payment_writes_transaction(client, clock):
    order_id = await paid(client, clock, promo=True)
    o = (await client.get(f"/api/orders/{order_id}")).json()
    total = o["goods"] + o["amount"] - o["discount"] + o["taxes"]
    [p] = await mine(client, "demo_card")
    last4 = (await client.get("/api/cards")).json()[0]["last4"]
    assert set(p) == {"id", "orderId", "trackingNumber", "provider", "kind", "status", "amountUsd", "amountUah",
                      "cardLast4", "createdAt"}
    assert (p["orderId"], p["trackingNumber"], p["kind"], p["status"]) == (order_id, o["trackingNumber"], "payment", "success")
    assert p["amountUsd"] == round(total, 2) == 18 + 22 - 4.40 + 2.84 and p["amountUah"] is None and p["cardLast4"] == last4
    assert datetime.fromisoformat(p["createdAt"]) == NOW


async def test_method_defaults_to_card(client, clock):
    """A client from before M4 sends no method: still the demo card payment."""
    order_id, card = await setup(client, clock)
    assert (await pay(client, order_id, {"cardId": card})).status_code == 200
    assert len(await mine(client, "demo_card")) == 1


async def test_total_usd():
    from app.payments import total_usd
    o = Order(amount=Decimal("22.00"), discount=Decimal("4.40"), taxes=Decimal("2.84"))
    assert total_usd(o) == Decimal("20.44")


async def test_cancel_before_departure_refunds(client, clock):
    order_id = await paid(client, clock, promo=True)
    clock.set(DEP - timedelta(seconds=1))  # 29 s after the payment
    r = await cancel(client, order_id)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled" and r.json()["eta"] is None
    refund, payment = await mine(client, "demo_card")  # newest first
    assert (refund["kind"], refund["status"], refund["amountUsd"], refund["orderId"]) == \
        ("refund", "success", payment["amountUsd"], order_id)
    assert payment["status"] == "reversed"  # shown as "Refunded", like a refunded mono payment (#152)
    assert (await cancel(client, order_id)).status_code == 409
    assert (await client.get(f"/api/orders/{order_id}/tracking")).status_code == 409
    for later in (60, 3600, 10 * 86400):  # never delivered, promo not given back
        clock.set(DEP + timedelta(seconds=later))
        assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "cancelled"
        assert order_id not in [n["orderId"] for n in (await client.get("/api/notices")).json()]
    o = await row(order_id)
    assert o.payment_status == "cancelled" and o.promo_id is not None
    card = (await client.get("/api/cards")).json()[0]["id"]
    r = await pay(client, await delivery_only_order(shop="American Eagle"), {"method": "card", "cardId": card, "promoId": await promo_id()})
    assert r.status_code == 409 and r.json()["message"] == "Promo already used"


async def test_cancel_after_departure_409(client, clock):
    order_id = await paid(client, clock)
    for t in (DEP, DEP + timedelta(seconds=5)):
        clock.set(t)
        r = await cancel(client, order_id)
        assert r.status_code == 409 and r.json() == {"message": "The drone has already left", "field": None, "code": None}
        assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "in_progress"
    assert (await row(order_id)).payment_status == "paid"
    assert [p["kind"] for p in await mine(client, "demo_card")] == ["payment"]


async def test_cancel_race_with_departure(client, clock):
    """Review Focus 2: a cancel at the very edge of departure either cancels (and no flight ever) or is 409 (and the
    flight goes on) — never both. The edge is clock.now() < departs_at, read after the row lock."""
    for edge in (DEP - timedelta(microseconds=1), DEP):
        order_id = await paid(client, clock)
        clock.set(edge)
        rs = await asyncio.gather(cancel(client, order_id), cancel(client, order_id))
        codes = sorted(r.status_code for r in rs)
        o = await row(order_id)
        kinds = [p["kind"] for p in await mine(client, "demo_card") if p["orderId"] == order_id]
        clock.set(DEP + timedelta(seconds=1))
        tracking = await client.get(f"/api/orders/{order_id}/tracking")
        if edge < DEP:  # the first cancel wins, the second sees it cancelled
            assert codes == [200, 409] and o.payment_status == "cancelled" and kinds == ["refund", "payment"]
            assert tracking.status_code == 409
        else:
            assert codes == [409, 409] and o.payment_status == "paid" and kinds == ["payment"]
            assert tracking.json()["stage"] == "sent"
        clock.set(NOW)


async def test_cancel_foreign_or_unpaid(client, clock):
    await setup(client, clock)
    unpaid = await delivery_only_order()  # not paid yet, delivery only: dropped like an order of goods (M6b.10), no refund
    r = await cancel(client, unpaid)
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and (await row(unpaid)).payment_status == "cancelled"
    assert (await cancel(client, unpaid)).status_code == 200  # a second press answers the same order
    r = await pay(client, unpaid, {"cardId": NO_ID})
    assert r.status_code == 409 and r.json()["message"] == "This order was cancelled"
    assert [p for p in await mine(client) if p["orderId"] == unpaid] == []
    order_id = await paid(client, clock)
    await register(client, "stranger@gmail.com")
    for oid in (order_id, NO_ID, "nope"):
        r = await cancel(client, oid)
        assert r.status_code == 404 and r.json() == {"message": "Order not found", "field": None, "code": None}, oid
    assert (await row(order_id)).payment_status == "paid"


async def test_payments_isolated(client, clock):
    await paid(client, clock)
    assert len(await mine(client)) > 1  # seed + the card payment
    await register(client, "stranger@gmail.com")
    assert (await client.get("/api/payments")).json() == []


async def test_payments_newest_first(client, clock):
    await paid(client, clock)
    times = [p["createdAt"] for p in await mine(client)]
    assert times == sorted(times, reverse=True)


async def test_seed_payments_are_demo_seed(client):
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    assert (await client.post("/api/auth/demo")).status_code == 201
    orders = (await client.get("/api/orders")).json()
    ps = await mine(client)
    paid_ids = {o["id"] for o in orders if o["paidAt"]}
    assert {p["orderId"] for p in ps} == paid_ids
    assert {(p["provider"], p["kind"], p["status"]) for p in ps} == {("demo_seed", "payment", "success")}
    by_id = {o["id"]: o for o in orders}
    assert all(p["amountUsd"] == round(sum(by_id[p["orderId"]][k] for k in ("goods", "amount", "taxes")), 2) for p in ps)
    assert all(by_id[p["orderId"]]["goods"] > 0 for p in ps)
    assert all(p["createdAt"] == by_id[p["orderId"]]["paidAt"] for p in ps)


async def test_unknown_method_422(client, clock):
    order_id, card = await setup(client, clock)
    assert (await pay(client, order_id, {"method": "cash", "cardId": card})).status_code == 422
    assert (await row(order_id)).payment_status == "unpaid" and await mine(client, "demo_card") == []


async def test_user_delete_cascades(client, clock):
    await paid(client, clock)
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Payment)) > 1
        await s.execute(delete(User))
        await s.commit()
        assert await s.scalar(select(func.count()).select_from(Payment)) == 0


async def test_downgrade_keeps_cancelled_orders_undelivered(client, clock):
    """Rolling back to 0004 drops payment_status: a cancelled order must not come back as paid (then delivered)."""
    order_id = await paid(client, clock)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    await engine.dispose()
    for step in ("downgrade", "upgrade"):
        to = "0004" if step == "downgrade" else "head"
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    o = await row(order_id)
    assert (o.payment_status, o.paid_at, o.departs_at) == ("unpaid", None, None)
    clock.set(DEP + timedelta(days=1))
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "awaiting_payment"


async def test_migration_0010_reverses_refunded_demo_payments(client, clock):
    """Rows written before #152: a cancelled demo payment stayed "success" → reversed; mono and unrefunded untouched."""
    refunded = await paid(client, clock)
    card = (await client.get("/api/cards")).json()[0]["id"]
    kept, mono = await delivery_only_order(), await delivery_only_order()
    for oid in (kept, mono):
        assert (await pay(client, oid, {"method": "card", "cardId": card})).status_code == 200
    clock.set(DEP - timedelta(seconds=1))
    for oid in (refunded, mono):
        assert (await cancel(client, oid)).status_code == 200
    async with session_factory() as s:
        for p in await s.scalars(select(Payment).where(Payment.provider == "demo_card")):
            p.status = "success"
            if str(p.order_id) == mono:  # a mono payment waiting for its refund: 0009/payments.py decide, not 0010
                p.provider = "mono"
        await s.commit()
    await engine.dispose()
    for _ in range(2):  # a second run changes nothing
        for step, to in (("downgrade", "0009"), ("upgrade", "head")):
            subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
        await engine.dispose()
        async with session_factory() as s:
            got = {(str(p.order_id), p.kind): p.status for p in await s.scalars(select(Payment))}
        assert (got[(refunded, "payment")], got[(refunded, "refund")]) == ("reversed", "success")
        assert got[(kept, "payment")] == got[(mono, "payment")] == "success"
