"""M6b hold: every payment re-arms the hold under shelf locks first; an unpaid order can be cancelled with no money
moved, or sent back to the cart. Giving goods back takes no shelf lock."""
import asyncio
import time
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import clock as clock_module, stock
from app.db import session_factory
from app.models import Order, OrderItem, Payment
from test_auth import register
from test_cards import add as add_card
from test_cart import PARA10, add, rows
from test_checkout import (IBU10, NOW, RUNS, buyers, checkout, count, never_oversold, refusal, seeded,  # noqa: F401
                           set_stock)
from test_orders import WORTH

HELD = NOW + stock.HOLD


def pay(c, order_id, card):
    return c.post(f"/api/orders/{order_id}/pay", json={"cardId": card})


def cancel(c, order_id):
    return c.post(f"/api/orders/{order_id}/cancel")


def back_to_cart(c, order_id):
    return c.post(f"/api/orders/{order_id}/back-to-cart")


async def last_pack(buyers, n=2):
    """The last pack of a shelf row, in the cart of n new users; the first one has checked it out at NOW."""
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=1)
    cs = await buyers(n)
    for c in cs:
        assert (await add(c, para)).status_code == 200
    r = await checkout(cs[0])
    assert r.status_code == 201, r.text
    return para, r.json()["id"], cs


async def later(request, seconds):
    await asyncio.sleep(seconds)
    return await request


async def holders(stock_id):
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(OrderItem).join(Order).where(
            OrderItem.stock_id == uuid.UUID(stock_id), stock.holding(clock_module.now())))


@pytest.mark.parametrize("run", RUNS)
async def test_payment_at_the_edge_of_the_hold_and_a_checkout(buyers, clock, monkeypatch, run):
    """A payment that starts just before held_until and another user's checkout just after it: one of them gets the
    pack, never both. The clock runs in real time from a few ms before the edge, so either can cross it first."""
    clock.set(NOW)
    para, order_id, (a, b) = await last_pack(buyers)
    card = (await add_card(a))["id"]
    # Even runs: the payment is sent first, some ms before the edge, and wins. Odd runs: the checkout is sent 1 ms before
    # the edge and the payment a few ms after it (its path to the shelf lock is shorter than checkout's), so the checkout
    # takes the pack and the payment's re-arm finds the hold over and the pack gone.
    checkout_first = run % 2
    start = HELD - timedelta(milliseconds=1 if checkout_first else 2 + run % 5 * 3)
    t0 = time.monotonic()
    monkeypatch.setattr(clock_module, "now", lambda: start + timedelta(seconds=time.monotonic() - t0))
    if checkout_first:
        c, p = await asyncio.gather(checkout(b), later(pay(a, order_id, card), 0.003 + run % 5 / 1000))
    else:
        p, c = await asyncio.gather(pay(a, order_id, card), checkout(b))
    assert (p.status_code, c.status_code) in ((200, 409), (409, 201)), (p.text, c.text)
    if p.status_code == 409:
        assert p.json() == refusal((para, "Paracetamol 500 mg", "10 tablets", 1, 0))
    assert await holders(para) == 1
    await never_oversold()


async def test_after_the_hold_another_user_takes_the_goods_and_the_payment_is_refused(buyers, clock):
    clock.set(NOW)
    para, order_id, (a, b) = await last_pack(buyers)
    card = (await add_card(a))["id"]
    clock.set(HELD)  # held_until itself: the hold is over
    assert (await checkout(b)).status_code == 201
    r = await pay(a, order_id, card)
    assert r.status_code == 409 and r.json() == refusal((para, "Paracetamol 500 mg", "10 tablets", 1, 0))
    o = (await a.get(f"/api/orders/{order_id}")).json()
    assert o["status"] == "awaiting_payment" and o["heldUntil"] is not None
    assert await count(Payment) == 0
    await never_oversold()


async def test_a_late_payment_goes_through_when_the_goods_are_still_there(client, clock):
    clock.set(NOW)
    await register(client)
    [para] = await rows(*PARA10)
    await add(client, para)
    order_id = (await checkout(client)).json()["id"]
    card = (await add_card(client))["id"]
    clock.set(HELD + timedelta(minutes=5))
    r = await pay(client, order_id, card)
    assert r.status_code == 200 and r.json()["status"] == "in_progress", r.text


async def test_every_payment_rearms_the_hold_in_its_own_transaction(client, clock):
    """Pressing Pay prolongs the hold, even when the payment itself is then refused (here: no card)."""
    clock.set(NOW)
    await register(client)
    [para] = await rows(*PARA10)
    await add(client, para)
    order_id = (await checkout(client)).json()["id"]
    clock.set(NOW + timedelta(minutes=10))
    r = await pay(client, order_id, str(uuid.uuid4()))
    assert (r.status_code, r.json()["message"]) == (422, "Choose a card")
    o = (await client.get(f"/api/orders/{order_id}")).json()
    assert datetime.fromisoformat(o["heldUntil"]) == NOW + timedelta(minutes=25)


async def test_cancel_before_takeoff_gives_the_goods_back_and_refunds_all(buyers, clock):
    clock.set(NOW)
    para, order_id, (a, b) = await last_pack(buyers)
    o = (await pay(a, order_id, (await add_card(a))["id"])).json()
    r = await cancel(a, order_id)
    assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text
    async with session_factory() as s:
        refund, payment = (await s.scalars(select(Payment).order_by(Payment.kind.desc()))).all()
    assert (refund.kind, payment.kind) == ("refund", "payment")
    assert refund.amount_usd == payment.amount_usd and float(payment.amount_usd) == round(
        o["goods"] + o["amount"] - o["discount"] + o["taxes"], 2) and o["goods"] == 3.2
    assert (await checkout(b)).status_code == 201
    await never_oversold()


async def test_cancel_an_unpaid_order(buyers, clock):
    clock.set(NOW)
    para, order_id, (a, b) = await last_pack(buyers)
    r = await cancel(a, order_id)
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["status"] == "cancelled" and first["heldUntil"] is None
    assert (await checkout(b)).status_code == 201  # at once, the same minute
    again = await cancel(a, order_id)  # a second press answers the same order
    assert again.status_code == 200 and again.json() == first
    assert await count(Payment) == 0
    await never_oversold()


async def test_an_unpaid_delivery_only_order_cancels_like_any_unpaid_order(client, clock):
    """Orders without lines (the old {shopId, address} shape, orders from before M6b): cancelled, nothing to release;
    back to the cart is still refused (no lines)."""
    clock.set(NOW)
    await register(client)
    shop = (await client.get("/api/shops")).json()[0]["id"]
    order_id = (await client.post("/api/orders", json={"shopId": shop, "address": WORTH})).json()["id"]
    assert (await back_to_cart(client, order_id)).status_code == 409
    r = await cancel(client, order_id)
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["lines"] == []
    assert (await client.get("/api/payments")).json() == []
    assert (await cancel(client, order_id)).status_code == 200  # a second press answers the same order
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "cancelled"


async def test_back_to_the_cart(client, clock):
    """One cancelled order, and a cart of its lines that are still available, each cut down to what is left."""
    clock.set(NOW)
    await register(client)
    [para], [ibu] = await rows(*PARA10), await rows(*IBU10)
    await add(client, para, 3)
    await add(client, ibu, 2)
    order_id = (await checkout(client)).json()["id"]
    clock.set(HELD + timedelta(minutes=1))  # the hold is over and others took the goods
    await set_stock(para, quantity=2)
    await set_stock(ibu, quantity=0)
    await add(client, para)  # something already in the cart: it is replaced
    r = await back_to_cart(client, order_id)
    assert r.status_code == 200, r.text
    assert [(ln["stockId"], ln["quantity"]) for ln in r.json()["lines"]] == [(para, 2)]
    assert (await client.get("/api/cart")).json() == r.json()
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "cancelled"
    assert await count(Order) == 1 and await count(Payment) == 0
    r = await back_to_cart(client, order_id)  # not unpaid any more
    assert r.status_code == 409


async def test_back_to_the_cart_of_another_user_is_404(buyers, clock):
    clock.set(NOW)
    _para, order_id, (_a, b) = await last_pack(buyers)
    assert (await back_to_cart(b, order_id)).status_code == 404
    assert (await cancel(b, order_id)).status_code == 404
