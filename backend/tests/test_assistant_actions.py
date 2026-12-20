"""Confirmed actions (app/assistant_actions.py): a proposal waits for the button, runs at most once, and the rules
are checked again when it runs. Proposals are made here as the M6 tools will make them: propose, commit, start."""
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

import pytest
from sqlalchemy import delete, func, select, text, update

from app import assistant_actions as actions
from app import cleanup, order_actions
from app.db import engine, session_factory
from app.main import app, lifespan
from app.models import AssistantAction, Drone, Payment, User
from app.settings import settings
from conftest import BACKEND
from helpers import new_order
from test_auth import post
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: autouse fixture)
from test_fleet import break_at, breakdown, demo_with_waiting_order, julia, later, new_orders
from test_mono import fake, paid as mono_paid  # noqa: F401 (fake: fixture)
from test_orders import patch_address
from test_pay import NOW, pay, promo_id, row

WALL = {"label": "26 Wall St, New York", "lng": -74.0100, "lat": 40.7070}
PINE = {"label": "80 Pine St, New York", "lng": -74.0070, "lat": 40.7060}
def owed(o):  # written out, not payments.total_usd: what the customer pays
    return float(o.goods_total + o.amount - o.discount + o.taxes)


ROUNDS = 20  # each race test repeats itself this many times in every run


async def owner(order_id):
    return (await row(order_id)).user_id


async def propose(kind, payload, user_id=None):
    user_id = user_id or await owner(payload["order"] if kind == "change_address" else payload["orders"][0])
    async with session_factory() as db:
        a = await actions.propose(db, user_id, kind, payload, {"title": "what the user sees"})
        await db.commit()
    await actions.start(a.id)
    return str(a.id)


def propose_cancel(*order_ids):
    return propose("cancel", {"orders": list(order_ids)})


def press(client, action_id, confirm=True):
    return post(client, f"/api/assistant/actions/{action_id}", {"confirm": confirm})


async def stored(action_id):
    async with session_factory() as s:
        return await s.get(AssistantAction, uuid.UUID(action_id))


async def refunds(order_id):
    async with session_factory() as s:
        return list(await s.scalars(select(Payment).where(Payment.order_id == uuid.UUID(order_id),
                                                          Payment.kind == "refund")))


async def thread_rows(action_id=None) -> str:
    """Everything the checkpoint tables hold (of one thread, or of all), bytea decoded, as one string."""
    found = []
    async with engine.connect() as c:
        for t in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            where = "WHERE thread_id = :t" if action_id else ""
            for r in await c.execute(text(f"SELECT * FROM {t} {where}"), {"t": action_id}):
                found += [v.decode("latin-1") if isinstance(v, bytes) else str(v) for v in r]
    return "\n".join(found)


@pytest.fixture
def cancels(monkeypatch):
    """Every call of order_actions.cancel, whoever makes it."""
    calls, real = [], order_actions.cancel

    async def counted(db, user, order_id):
        calls.append(order_id)
        return await real(db, user, order_id)

    monkeypatch.setattr(order_actions, "cancel", counted)
    return calls


async def another_paid(client, orders, clock, advance=3600):
    clock.advance(advance)
    o = (await new_order(client, orders[0]["shop"])).json()["id"]
    card = (await client.get("/api/cards")).json()[0]["id"]
    assert (await pay(client, o, {"cardId": card})).status_code == 200
    return o


async def test_three_parallel_confirmations_run_once(client, clock, cancels):
    """Review Focus 1: LangGraph runs parallel resumes twice; the claim in assistant_actions lets one through."""
    o, orders = await demo_with_waiting_order(client, clock)
    for run in range(ROUNDS):
        if run:
            o = await another_paid(client, orders, clock)
        a = await propose_cancel(o)
        cancels.clear()
        rs = await asyncio.gather(*(later(i * (run % 4) * 0.003, press(client, a)) for i in range(3)))
        assert [r.status_code for r in rs] == [200] * 3, [r.text for r in rs]
        assert {r.json()["status"] for r in rs} <= {"running", "done"}
        assert cancels == [o]  # execute ran once
        assert (await row(o)).payment_status == "cancelled" and len(await refunds(o)) == 1
        again = (await press(client, a)).json()
        assert again["status"] == "done" and [(x["orderId"], x["ok"]) for x in again["lines"]] == [(o, True)]
        assert cancels == [o] and await thread_rows(a) == ""


async def test_cancel_refunds_in_full_and_ends_the_thread(client, clock):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    assert await thread_rows(a)  # the thread waits at the interrupt
    r = await press(client, a)
    assert r.status_code == 200, r.text
    total = owed(await row(o))
    assert r.json() == {"id": a, "kind": "cancel", "status": "done", "card": {"title": "what the user sees"},
                        "message": None, "expiresInSeconds": 0,
                        "lines": [{"orderId": o, "ok": True, "text": f"${total:.2f} refunded.", "amount": total, "items": None}]}
    [refund] = await refunds(o)
    assert float(refund.amount_usd) == total and (await row(o)).payment_status == "cancelled"
    assert await thread_rows() == ""


async def test_keep_changes_nothing(client, clock, cancels):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    r = await press(client, a, confirm=False)
    assert r.status_code == 200 and r.json()["status"] == "declined" and r.json()["lines"] == []
    assert (await press(client, a)).json()["status"] == "declined"  # the button cannot be taken back
    assert not cancels and (await row(o)).payment_status == "paid" and await thread_rows() == ""


async def test_confirm_must_be_a_boolean(client, clock):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    for body in ({"confirm": "yes"}, {"confirm": 1}, {}):
        assert (await post(client, f"/api/assistant/actions/{a}", body)).status_code == 422
    assert (await stored(a)).status == "pending"


async def test_expired_after_5_minutes(client, clock, cancels):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    clock.advance(5 * 60)
    for confirm in (True, False, True):
        r = await press(client, a, confirm)
        assert r.status_code == 200 and r.json()["status"] == "expired" and r.json()["lines"] == []
    assert not cancels and (await row(o)).payment_status == "paid"
    assert (await cleanup.run())["assistant_threads"] == 1 and await thread_rows() == ""


async def test_cancel_of_goods_with_a_promo_refunds_everything_paid(client, clock):
    """No other test pins goods and a promo together: the promo takes delivery only, the refund is all of the payment."""
    _, orders = await demo_with_waiting_order(client, clock)  # a demo account (the assistant is for demos), its card
    card = (await client.get("/api/cards")).json()[0]["id"]
    o = (await new_order(client, "American Eagle")).json()["id"]
    r = await pay(client, o, {"method": "card", "cardId": card, "promoId": await promo_id()})
    assert r.status_code == 200, r.text
    order = await row(o)
    assert order.goods_total > 0 and order.discount > 0
    assert order.discount == (order.amount * Decimal("0.20")).quantize(Decimal("0.01"), ROUND_HALF_UP)  # delivery only
    assert order.discount != ((order.goods_total + order.amount) * Decimal("0.20")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    total = float(order.goods_total + order.amount - order.discount + order.taxes)
    assert total != float(order.goods_total + order.amount + order.taxes)
    r = await press(client, await propose_cancel(o))
    assert r.status_code == 200, r.text
    assert r.json()["lines"] == [{"orderId": o, "ok": True, "text": f"${total:.2f} refunded.", "amount": total, "items": None}]
    [refund] = await refunds(o)
    assert float(refund.amount_usd) == total


async def test_address_change(client, clock):
    _, orders = await demo_with_waiting_order(client, clock)
    o = (await new_order(client, orders[0]["shop"])).json()
    a = await propose("change_address", {"order": o["id"], "version": o["version"], "address": WALL})
    r = (await press(client, a)).json()
    after = await row(o["id"])
    assert (after.address, after.lng, after.lat, after.version) == (*WALL.values(), o["version"] + 1)
    total = owed(after)
    assert r["status"] == "done" and r["lines"] == [{
        "orderId": o["id"], "ok": True, "text": f"New total ${total:.2f}. Pay on the order screen.", "amount": total, "items": None}]


async def test_address_changed_by_the_button_meanwhile_is_refused(client, clock):
    """Review Focus 3: the card shows a price for one version of the order; another version is never changed."""
    _, orders = await demo_with_waiting_order(client, clock)
    o = (await new_order(client, orders[0]["shop"])).json()
    a = await propose("change_address", {"order": o["id"], "version": o["version"], "address": WALL})
    assert (await patch_address(client, o["id"], PINE, o["version"])).status_code == 200
    r = (await press(client, a)).json()
    assert r["status"] == "done"
    assert r["lines"] == [{"orderId": o["id"], "ok": False, "text": "The order has changed. Check the new price.",
                           "amount": None, "items": None}]
    after = await row(o["id"])
    assert (after.address, after.version) == (PINE["label"], o["version"] + 1)


async def test_address_change_without_a_version_is_refused(client, clock):
    """same_version() skips its check for None; an action must never change an order it cannot check."""
    _, orders = await demo_with_waiting_order(client, clock)
    o = (await new_order(client, orders[0]["shop"])).json()
    for version in (None, "1", True):
        a = await propose("change_address", {"order": o["id"], "version": version, "address": WALL})
        r = (await press(client, a)).json()
        assert (r["status"], r["lines"][0]["ok"], r["lines"][0]["text"]) == (
            "done", False, "The order has changed. Check the new price.")
    after = await row(o["id"])
    assert (after.address, after.version) == (o["address"], o["version"])


async def test_breakdown_after_the_card_does_not_refuse_the_cancel(client, clock):
    """Review Focus 3: a cancel has no version check. The breakdown moves the order and raises its version."""
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    before = await row(o)
    assert (await breakdown(client, o)).status_code == 200
    moved = await row(o)
    assert moved.version == before.version + 1 and moved.departs_at > before.departs_at
    r = (await press(client, a)).json()
    assert r["status"] == "done" and r["lines"][0]["ok"]
    [refund] = await refunds(o)
    assert float(refund.amount_usd) == owed(before) == owed(moved)
    assert (await row(o)).payment_status == "cancelled"


async def test_cancel_of_three_racing_a_breakdown_of_their_drone(client, clock, monkeypatch):
    """The breakdown holds the fleet and takes the drone's orders; the action holds one order at a time and never
    the fleet. With two order locks at once this deadlocks. The breakdown starts 0-6 ms after the action reaches its
    first, second or third order, in turn, so the two really overlap."""
    monkeypatch.setattr(settings, "assistant_demo_only", False)
    card = await julia(client, clock, monkeypatch, 1)
    async with session_factory() as s:  # the `catalog` fixture made five drones: leave one, so all three wait for it
        await s.execute(delete(Drone).where(Drone.code != "DX-01"))
        await s.commit()
    real, seen, racing = order_actions.cancel, [], []

    async def cancel(db, user, order_id):
        if len(seen) == run % 3:
            racing.append(asyncio.create_task(later(run % 4 * 0.002, break_at(ids[1]))))
        seen.append(order_id)
        return await real(db, user, order_id)

    monkeypatch.setattr(order_actions, "cancel", cancel)
    for run in range(ROUNDS):
        clock.advance(4 * 3600)
        ids = await new_orders(3)
        for i in ids:
            assert (await pay(client, i, {"cardId": card})).status_code == 200
        assert len({(await row(i)).drone_id for i in ids}) == 1
        ids.reverse()  # not the order of takeoff, in which the breakdown locks them
        a = await propose_cancel(*ids)
        seen.clear()
        try:  # the bound is not the deadlock detector (Postgres is, after 1 s); it only keeps a hang from lasting
            r = await asyncio.wait_for(press(client, a), 120)
            await asyncio.wait_for(racing[0], 120)  # raises what the breakdown raised
        finally:  # a failed round must not leave the breakdown running into the next test's TRUNCATE
            for t in racing:
                t.cancel()
            await asyncio.gather(*racing, return_exceptions=True)
            racing.clear()
        assert r.status_code == 200 and r.json()["status"] == "done", r.text
        assert [x["ok"] for x in r.json()["lines"]] == [True] * 3 and seen == ids, r.text
        for i in ids:
            assert (await row(i)).payment_status == "cancelled" and len(await refunds(i)) == 1


async def test_three_orders_one_in_the_air(client, clock):
    """Review Focus 5: one refusal does not stop the others, and the refused order has its reason."""
    o, orders = await demo_with_waiting_order(client, clock)
    in_air = next(x["id"] for x in orders if x["status"] == "in_progress")
    b = await another_paid(client, orders, clock, advance=0)
    a = await propose_cancel(o, in_air, b)
    r = (await press(client, a)).json()
    assert r["status"] == "done"
    assert [(x["orderId"], x["ok"]) for x in r["lines"]] == [(o, True), (in_air, False), (b, True)]
    assert [x["text"] for x in r["lines"]] == [r["lines"][0]["text"], "The drone has already left", r["lines"][2]["text"]]
    assert r["lines"][1]["amount"] is None and r["lines"][0]["text"].endswith(" refunded.")
    assert [(await row(i)).payment_status for i in (o, in_air, b)] == ["cancelled", "paid", "cancelled"]
    assert len(await refunds(o)) == len(await refunds(b)) == 1 and not await refunds(in_air)


async def test_mono_order_ends_in_cancelling(client, clock, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "assistant_demo_only", False)
    o, inv = await mono_paid(client, clock, fake)
    a = await propose_cancel(o)
    r = (await press(client, a)).json()
    assert r["status"] == "done"
    assert r["lines"] == [{"orderId": o, "ok": True, "text": "Your refund is being processed.", "amount": None, "items": None}]
    assert (await row(o)).payment_status == "cancelling" and [c["invoiceId"] for c in fake.cancels] == [inv]


async def test_another_users_action_is_404(client, clock, cancels):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    async with from_ip("10.9.4.9") as nobody:
        assert (await press(nobody, a)).status_code == 401
    async with from_ip("10.9.4.1") as other:
        await demo(other)
        for confirm in (True, False):
            assert (await press(other, a, confirm)).status_code == 404
        assert (await press(other, str(uuid.uuid4()))).status_code == 404
        assert (await press(other, "nonsense")).status_code == 404
    assert (await stored(a)).status == "pending" and not cancels and (await row(o)).payment_status == "paid"


PROPOSE_IN_ANOTHER_PROCESS = """
import asyncio, sys, uuid
from datetime import datetime
from app import assistant_actions as actions, clock
from app.db import session_factory
clock.now = lambda: datetime.fromisoformat(sys.argv[1])
async def main():
    async with session_factory() as db:
        a = await actions.propose(db, uuid.UUID(sys.argv[2]), "cancel", {"orders": [sys.argv[3]]}, {})
        await db.commit()
    await actions.start(a.id)
    print(a.id)
asyncio.run(main())
"""


async def test_action_survives_an_api_restart(client, clock):
    """The proposal and its graph thread are made by another process, which then ends; this one confirms it."""
    o, _ = await demo_with_waiting_order(client, clock)
    a = subprocess.run([sys.executable, "-c", PROPOSE_IN_ANOTHER_PROCESS, NOW.isoformat(), str(await owner(o)), o],
                       cwd=BACKEND, env=os.environ, check=True, capture_output=True, text=True).stdout.strip()
    r = (await press(client, a)).json()
    assert r["status"] == "done" and r["lines"][0]["ok"] and (await row(o)).payment_status == "cancelled"


async def test_running_for_2_minutes_is_failed_and_never_run_again(client, clock, cancels):
    """The API died between the claim and the end: nobody knows what was done, so nothing runs it again."""
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    async with session_factory() as s:  # the claim, and then the process is gone
        await s.execute(update(AssistantAction).where(AssistantAction.id == uuid.UUID(a)).values(
            status="running", expires_at=clock.value + timedelta(seconds=actions.RUN_S)))
        await s.commit()
    r = (await press(client, a)).json()
    assert (r["status"], r["message"]) == ("running", None)
    clock.advance(actions.RUN_S)
    for confirm in (True, False):
        r = (await press(client, a, confirm)).json()
        assert (r["status"], r["message"], r["lines"]) == ("failed", "Check your orders.", [])
    assert not cancels and (await row(o)).payment_status == "paid"


async def test_a_lost_thread_fails_the_action_at_once(client, clock, cancels):
    o, _ = await demo_with_waiting_order(client, clock)
    a = await propose_cancel(o)
    async with engine.begin() as c:
        await c.execute(text("DELETE FROM checkpoints"))
    r = (await press(client, a)).json()
    assert (r["status"], r["message"]) == ("failed", "Check your orders.")
    assert not cancels and (await row(o)).payment_status == "paid"
    assert (await press(client, a)).json()["status"] == "failed"


async def test_new_proposal_declines_the_previous_pending_one(client, clock, cancels):
    o, orders = await demo_with_waiting_order(client, clock)
    async with from_ip("10.9.4.2") as other:
        await demo(other)
        theirs = (await other.get("/api/orders")).json()[0]["id"]
        foreign = await propose_cancel(theirs)
        first = await propose_cancel(o)
        second = await propose_cancel(o)
        assert [(await stored(x)).status for x in (foreign, first, second)] == ["pending", "declined", "pending"]
        assert await thread_rows(first) == "" and await thread_rows(second) and await thread_rows(foreign)
        assert (await press(client, first)).json()["status"] == "declined" and not cancels
        assert (await press(client, second)).json()["status"] == "done" and cancels == [o]


async def test_checkpoints_hold_nothing_personal(client, clock, monkeypatch):
    """The graph's state is the action id and the decision: no address, no order and no user in the checkpoint tables,
    before the button and while the action runs."""
    _, orders = await demo_with_waiting_order(client, clock)
    o = (await new_order(client, orders[0]["shop"])).json()
    a = await propose("change_address", {"order": o["id"], "version": o["version"], "address": WALL})
    seen = [await thread_rows()]
    real = order_actions.change_address

    async def spy(*args):
        seen.append(await thread_rows())
        return await real(*args)

    monkeypatch.setattr(order_actions, "change_address", spy)
    assert (await press(client, a)).json()["lines"][0]["ok"]
    assert len(seen) == 2 and all(a in s for s in seen)
    for s in seen:
        for secret in (WALL["label"], "Wall", o["address"], o["id"], str(await owner(o["id"])), str(WALL["lng"])):
            assert secret not in s
    assert await thread_rows() == ""


async def test_cleanup_removes_threads_without_a_live_action(client, clock):
    """An account deleted with a card on screen: its action goes by the cascade, the thread by the cleanup."""
    o, _ = await demo_with_waiting_order(client, clock)
    gone, kept = await propose_cancel(o), None
    async with from_ip("10.9.4.3") as other:
        await demo(other)
        kept = await propose_cancel((await other.get("/api/orders")).json()[0]["id"])
    async with session_factory() as s:
        await s.delete(await s.get(User, await owner(o)))
        await s.commit()
        assert await s.scalar(select(func.count()).select_from(AssistantAction)) == 1
    assert (await cleanup.run())["assistant_threads"] == 1
    assert await thread_rows(gone) == "" and await thread_rows(kept)


async def test_api_start_creates_the_checkpoint_tables(monkeypatch, caplog):
    async def tables():
        async with engine.connect() as c:
            return set(await c.scalars(text("SELECT tablename FROM pg_tables WHERE tablename LIKE 'checkpoint%'")))

    names = {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}
    try:
        async with engine.begin() as c:
            await c.execute(text(f"DROP TABLE {', '.join(names)}"))
        async with lifespan(app):
            assert await tables() == names
        async with lifespan(app):  # and again, with the tables there
            pass

        async def down():
            raise RuntimeError("postgresql://user:secret@host/db")

        monkeypatch.setattr(actions, "setup", down)
        async with lifespan(app):  # the API still starts
            pass
        assert "checkpoint tables not set up: RuntimeError" in caplog.text and "secret" not in caplog.text
    finally:
        monkeypatch.undo()
        await actions.setup()


def test_checkpoint_url(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://u:p%40ss@db.example:5433/dronex?ssl=require")
    assert actions.checkpoint_url() == "postgresql://u:p%40ss@db.example:5433/dronex?sslmode=require"
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://u:p@localhost/dronex")
    assert actions.checkpoint_url() == "postgresql://u:p@localhost/dronex"


def test_langsmith_is_off():
    from langsmith import utils
    assert os.environ["LANGSMITH_TRACING"] == os.environ["LANGSMITH_TRACING_V2"] == "false"
    assert utils.tracing_is_enabled() is False


def test_migration_0016_down_and_up_and_no_drift():
    """The model equals the migrations, and autogenerate ignores the checkpointer's own tables."""
    try:
        for step, to in (("downgrade", "0015"), ("upgrade", "head")):
            subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
        r = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=BACKEND, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    finally:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)


async def test_order_cancel_is_one_function(client, clock, cancels):
    """The button on the live map calls the same order_actions.cancel as the agent."""
    o, _ = await demo_with_waiting_order(client, clock)
    assert (await client.post(f"/api/orders/{o}/cancel")).json()["status"] == "cancelled" and cancels == [o]
    r = await client.post(f"/api/orders/{o}/cancel")  # #337: a refunded order is not "not paid"
    assert r.status_code == 409 and r.json()["message"] == "This order was already cancelled"


async def test_unpaid_and_paid_cancelled_in_one_card(client, clock, cancels):
    """#337: a never-paid order is dropped by cancel_unpaid, as on the order screen: no refund row."""
    o, orders = await demo_with_waiting_order(client, clock)
    unpaid = next(x["id"] for x in orders if x["status"] == "awaiting_payment")
    r = (await press(client, await propose("cancel", {"orders": [unpaid, o], "unpaid": [unpaid]}))).json()
    total = owed(await row(o))
    assert r["status"] == "done" and r["lines"] == [
        {"orderId": unpaid, "ok": True, "text": "Nothing was charged.", "amount": 0.0, "items": None},
        {"orderId": o, "ok": True, "text": f"${total:.2f} refunded.", "amount": total, "items": None}]
    assert cancels == [o] and not await refunds(unpaid) and len(await refunds(o)) == 1
    assert [(await row(i)).payment_status for i in (unpaid, o)] == ["cancelled", "cancelled"]
    history = (await client.get("/api/assistant/messages")).json()
    assert history[-1]["text"].endswith(f"are cancelled. ${total:,.2f} is refunded.")


async def test_unpaid_on_the_card_but_paid_since_is_not_cancelled(client, clock):
    """#337: the user agreed to drop an unpaid order, not to cancel a paid one with a refund and lose its slot."""
    o, orders = await demo_with_waiting_order(client, clock)
    unpaid = next(x["id"] for x in orders if x["status"] == "awaiting_payment")
    a = await propose("cancel", {"orders": [unpaid, o], "unpaid": [unpaid]})
    card = (await client.get("/api/cards")).json()[0]["id"]
    assert (await pay(client, unpaid, {"cardId": card})).status_code == 200
    r = (await press(client, a)).json()
    assert [(x["orderId"], x["ok"], x["text"]) for x in r["lines"]] == [
        (unpaid, False, actions.PAID_SINCE), (o, True, r["lines"][1]["text"])]
    assert (await row(unpaid)).payment_status == "paid" and not await refunds(unpaid)


# M6b: add_to_cart, run by cart.add (the product screen's function) when the button is pressed

async def cart_lines(email) -> list[tuple[str, str, int]]:
    from app.models import CartItem, Product, Shop, Stock, Variant
    async with session_factory() as s:
        return [tuple(r) for r in await s.execute(
            select(Shop.name, Product.name, CartItem.quantity).join(Stock, Stock.id == CartItem.stock_id)
            .join(Shop, Shop.id == Stock.shop_id).join(Variant, Variant.id == Stock.variant_id)
            .join(Product, Product.id == Variant.product_id).join(User, User.id == CartItem.user_id)
            .where(User.email == email).order_by(Product.name))]


async def propose_add(client, email, shop, quantity=1, replace=None):
    """replace: the name of the shop whose cart the card said it replaces (stored as its id), or None."""
    from test_assistant_tools import PARA, shelf_row
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == email))
    sid = await shelf_row(email, shop, *PARA)
    from test_assistant_tools import shop_id
    replace = replace and await shop_id(replace)
    fp = None
    if replace:  # what the real proposal stores: the cart the card says it drops
        from app import cart
        async with session_factory() as s:
            fp = cart.fingerprint(await cart.get(s, await s.get(User, uid)))
    return await propose("add_to_cart", {"stock": str(sid), "quantity": quantity, "replace": replace, "cart": fp}, uid)


@pytest.fixture
def adds(monkeypatch):
    """Every call of cart.add, whoever makes it."""
    from app import cart
    calls, real = [], cart.add

    async def counted(db, user, stock_id, quantity, replace=False):
        calls.append((str(stock_id), quantity, replace))
        return await real(db, user, stock_id, quantity, replace)

    monkeypatch.setattr(cart, "add", counted)
    return calls


async def test_three_parallel_add_to_cart_presses_add_once(client, clock, adds):
    """As Review Focus 1 of M6: the claim lets one press through, so the product is added once."""
    clock.set(NOW)
    me = await demo(client)
    for run in range(ROUNDS):
        async with session_factory() as s:
            from app.models import CartItem
            await s.execute(delete(CartItem))
            await s.commit()
        a = await propose_add(client, me["email"], "Meds Pharmacy", 2)
        adds.clear()
        rs = await asyncio.gather(*(later(i * (run % 4) * 0.003, press(client, a)) for i in range(3)))
        assert [r.status_code for r in rs] == [200] * 3, [r.text for r in rs]
        assert len(adds) == 1 and await cart_lines(me["email"]) == [("Meds Pharmacy", "Paracetamol 500 mg", 2)]
        assert (await press(client, a)).json()["status"] == "done" and len(adds) == 1
        assert await thread_rows(a) == ""


async def test_add_to_cart_says_what_is_in_the_cart(client, clock):
    clock.set(NOW)
    me = await demo(client)
    a = await propose_add(client, me["email"], "Meds Pharmacy", 2)
    r = (await press(client, a)).json()
    assert r["status"] == "done" and r["kind"] == "add_to_cart"
    assert r["lines"] == [{"orderId": None, "ok": True, "amount": 6.4, "items": 2,
                           "text": "Your cart from Meds Pharmacy: 2 × Paracetamol 500 mg, 10 tablets. Goods $6.40."}]
    listed = (await client.get("/api/assistant/messages")).json()
    assert listed[-1]["text"] == ("Done. Your cart from Meds Pharmacy: 2 × Paracetamol 500 mg, 10 tablets. "
                                  "Goods $6.40. Check out and pay on the cart screen.")


async def test_add_to_cart_replaces_another_shops_cart(client, clock):
    from test_assistant_tools import PARA, add_to_cart
    clock.set(NOW)
    me = await demo(client)
    await add_to_cart(me["email"], "Meds Pharmacy", *PARA)
    await add_to_cart(me["email"], "Meds Pharmacy", "Ibuprofen 200 mg", "10 tablets")
    a = await propose_add(client, me["email"], "Seaport Drugstore", 1, replace="Meds Pharmacy")
    line = (await press(client, a)).json()["lines"][0]
    assert line["ok"] and line["items"] == 1  # the new cart's units, not the 2 that were dropped
    assert await cart_lines(me["email"]) == [("Seaport Drugstore", "Paracetamol 500 mg", 1)]


async def test_replace_card_refused_when_the_same_shops_cart_changed(client, clock):
    """#336: the card said the cart of 3 is dropped; it became 5 in another tab: nothing is replaced."""
    from test_assistant_tools import PARA, add_to_cart
    clock.set(NOW)
    me = await demo(client)
    await add_to_cart(me["email"], "Meds Pharmacy", *PARA, 3)
    a = await propose_add(client, me["email"], "Seaport Drugstore", 1, replace="Meds Pharmacy")
    await add_to_cart(me["email"], "Meds Pharmacy", *PARA, 2)
    line = (await press(client, a)).json()["lines"][0]
    assert line["ok"] is False and line["text"] == "Your cart from Meds Pharmacy changed. Ask again."
    assert await cart_lines(me["email"]) == [("Meds Pharmacy", "Paracetamol 500 mg", 5)]


async def empty_cart():
    from app.models import CartItem
    async with session_factory() as s:
        await s.execute(delete(CartItem))
        await s.commit()


@pytest.mark.parametrize("meanwhile, ok, after", [
    # the cart was emptied after the card: a plain add
    ([], True, [("Seaport Drugstore", "Paracetamol 500 mg", 1)]),
    # the cart is already the card's shop: a plain add, nothing dropped
    ([("Seaport Drugstore", "Ibuprofen 200 mg")], True,
     [("Seaport Drugstore", "Ibuprofen 200 mg", 1), ("Seaport Drugstore", "Paracetamol 500 mg", 1)]),
    # review of #305: the cart moved to a third shop the card never named; it stays, nothing is added
    ([("Tribeca Care Pharmacy", "Paracetamol 500 mg"), ("Tribeca Care Pharmacy", "Ibuprofen 200 mg"),
      ("Tribeca Care Pharmacy", "Aspirin 325 mg")], False,
     [("Tribeca Care Pharmacy", "Aspirin 325 mg", 1), ("Tribeca Care Pharmacy", "Ibuprofen 200 mg", 1),
      ("Tribeca Care Pharmacy", "Paracetamol 500 mg", 1)]),
])
async def test_replace_card_rechecks_the_cart_when_pressed(client, clock, meanwhile, ok, after):
    """The card for Seaport said it replaces the Meds cart; the cart changed before the press."""
    from test_assistant_tools import PARA, add_to_cart
    clock.set(NOW)
    me = await demo(client)
    await add_to_cart(me["email"], "Meds Pharmacy", *PARA)
    a = await propose_add(client, me["email"], "Seaport Drugstore", 1, replace="Meds Pharmacy")
    await empty_cart()
    for shop, product in meanwhile:
        await add_to_cart(me["email"], shop, product, "20 tablets" if product == "Aspirin 325 mg" else "10 tablets")
    line = (await press(client, a)).json()["lines"][0]
    assert line["ok"] is ok, line
    if not ok:
        assert line["text"] == "Your cart changed and now has items from Tribeca Care Pharmacy"
    assert await cart_lines(me["email"]) == after


async def test_add_to_cart_checks_again_when_pressed(client, clock):
    """The card does not replace, but the cart is now another shop's: cart.add refuses, nothing changes."""
    from test_assistant_tools import PARA, add_to_cart
    clock.set(NOW)
    me = await demo(client)
    a = await propose_add(client, me["email"], "Seaport Drugstore")
    await add_to_cart(me["email"], "Meds Pharmacy", *PARA)
    r = (await press(client, a)).json()
    assert r["status"] == "done" and r["lines"][0]["ok"] is False
    assert r["lines"][0]["text"] == "Your cart changed and now has items from Meds Pharmacy"
    assert await cart_lines(me["email"]) == [("Meds Pharmacy", "Paracetamol 500 mg", 1)]
    assert (await client.get("/api/assistant/messages")).json()[-1]["text"] == (
        "Nothing was added to your cart: your cart changed and now has items from Meds Pharmacy.")


async def test_another_guests_shelf_row_is_refused(client, clock):
    """A payload whose shelf row is not on the user's own shelves (cart.add's 404): nothing is added."""
    clock.set(NOW)
    me = await demo(client)
    async with from_ip("10.9.0.7") as other:
        them = await demo(other)
    from test_assistant_tools import PARA, shelf_row
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == me["email"]))
    foreign = await shelf_row(them["email"], "Meds Pharmacy", *PARA)
    a = await propose("add_to_cart", {"stock": str(foreign), "quantity": 1, "replace": False}, uid)
    r = (await press(client, a)).json()
    assert r["lines"][0]["ok"] is False and r["lines"][0]["text"] == "Product not found"
    assert await cart_lines(me["email"]) == [] and await cart_lines(them["email"]) == []


async def test_migration_0019_down_and_up(client, clock):
    """The downgrade drops what the old checks refuse: add_to_cart actions and the cart button."""
    from app.models import AssistantMessage
    clock.set(NOW)
    me = await demo(client)
    a = await propose_add(client, me["email"], "Meds Pharmacy")
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == me["email"]))
        s.add(AssistantMessage(user_id=uid, role="assistant", text="Open your cart", button="cart",
                               action_id=uuid.UUID(a)))
        await s.commit()
    try:
        subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0018"], cwd=BACKEND, check=True)
        async with session_factory() as s:
            assert await s.scalar(select(func.count()).select_from(AssistantAction)) == 0
            m = await s.scalar(select(AssistantMessage))
            assert (m.text, m.button, m.action_id) == ("Open your cart", None, None)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
        r = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=BACKEND, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    finally:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
