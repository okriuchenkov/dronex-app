"""plata by mono: invoices, signed webhooks, order and refunds, reconciliation. mono itself is FakeMono (mono._call
replaced), with its own ECDSA key; nothing leaves the process."""
import asyncio
import base64
import json
import logging
import math
import subprocess
import sys
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select

from app import flight, mono, payments
from app.db import engine, session_factory
from app.models import Order, Payment
from app.settings import settings
from conftest import BACKEND
from helpers import add_orders, delivery_only_order
from test_cards import register
from test_pay import NOW, pay, promo_id, redemptions, row, setup
from test_payments import cancel, mine

TOKEN = "test-token-not-a-secret"
DEP = NOW + timedelta(seconds=flight.HOLD_S)


def pem(key) -> str:
    raw = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(raw).decode()


class FakeMono:
    """mono's API as the docs describe it (https://monobank.ua/api-docs/acquiring/methods/ia, .../dev/webhooks)."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.calls, self.created, self.cancels, self.status = [], [], [], {}
        self.fail: set[str] = set()  # paths that answer with an error
        self.cancel_status = "processing"
        self.cancel_delay = 0.0
        self.cancel_answer = None  # set: cancel answers this instead

    def __call__(self, method, path, body=None):
        self.calls.append(path)
        if path.split("?")[0] in self.fail:
            raise mono.MonoError("HTTPError")
        if path == "/api/merchant/pubkey":
            return {"key": pem(self.key)}
        if path == "/api/merchant/invoice/create":
            self.created.append(body)
            inv = f"p2_{len(self.created)}"
            return {"invoiceId": inv, "pageUrl": f"https://pay.mbnk.biz/{inv}"}
        if path.startswith("/api/merchant/invoice/status?invoiceId="):
            return self.status[path.split("=", 1)[1]]
        if path == "/api/merchant/invoice/cancel":
            import time
            time.sleep(self.cancel_delay)  # runs in a worker thread, like the real HTTP call
            self.cancels.append(body)
            if self.cancel_answer is not None:
                return self.cancel_answer
            return {"status": self.cancel_status, "createdDate": "2026-12-15T12:00:00Z", "modifiedDate": "2026-12-15T12:00:00Z"}
        raise AssertionError(path)

    def sign(self, body: bytes, key=None) -> str:
        return base64.b64encode((key or self.key).sign(body, ec.ECDSA(hashes.SHA256()))).decode()


@pytest.fixture
def fake(monkeypatch):
    f = FakeMono()
    monkeypatch.setattr(settings, "mono_token", TOKEN)
    monkeypatch.setattr(settings, "mono_uah_per_usd", 41.5)
    monkeypatch.setattr(mono, "_call", f)
    monkeypatch.setattr(mono, "_key", None)
    return f


def at(seconds: float) -> str:
    return (NOW + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def invoice(inv, status, t, **kw):
    """mono's invoice status (the webhook body is the same), modified at NOW + t seconds."""
    return {"invoiceId": inv, "status": status, "amount": 100, "ccy": 980, "createdDate": at(0), "modifiedDate": at(t),
            "reference": "r", **kw}


def webhook(client, fake, data, key=None, sign=True):
    body = json.dumps(data).encode()
    headers = {"content-type": "application/json"} | ({"X-Sign": fake.sign(body, key)} if sign else {})
    return client.post("/api/payments/mono/webhook", content=body, headers=headers)


async def pay_mono(client, order_id, **kw):
    return await pay(client, order_id, {"method": "mono"} | kw)


async def pending(client, clock, fake, promo=False):
    """Julia's unpaid order with a mono invoice at NOW; returns (order_id, invoice_id)."""
    order_id, _ = await setup(client, clock)
    r = await pay_mono(client, order_id, **({"promoId": await promo_id()} if promo else {}))
    assert r.status_code == 200, r.text
    return order_id, r.json()["pageUrl"].rsplit("/", 1)[1]


async def paid(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    assert (await webhook(client, fake, invoice(inv, "success", 1))).status_code == 200
    return order_id, inv


async def status(client, order_id):
    return (await client.get(f"/api/orders/{order_id}")).json()["status"]


async def test_signature_matches_mono_docs_example(monkeypatch):
    """The example from https://monobank.ua/api-docs/acquiring/dev/webhooks (Python): our format reading agrees."""
    key = ("LS0tLS1CRUdJTiBQVUJMSUMgS0VZLS0tLS0KTUZrd0V3WUhLb1pJemowQ0FRWUlLb1pJemowREFRY0RRZ0FFQUc1LzZ3NnZubGJZb0Zm"
           "RHlYWE4vS29CbVVjTgo3NWJSUWg4MFBhaEdldnJoanFCQnI3OXNSS0JSbnpHODFUZVQ5OEFOakU1c0R3RmZ5Znhub0ZJcmZBPT0KLS0t"
           "LS1FTkQgUFVCTElDIEtFWS0tLS0tCg==")
    sign = "MEUCIQC/mVKhi8FKoayul2Mim3E2oaIOCNJk5dEXxTqbkeJSOQIgOM0hsW0qcP2H8iXy1aQYpmY0SJWEaWur7nQXlKDCFxA="
    body = b'''{
  "invoiceId": "p2_9ZgpZVsl3",
  "status": "created",
  "failureReason": "string",
  "amount": 4200,
  "ccy": 980,
  "finalAmount": 4200,
  "createdDate": "2019-08-24T14:15:22Z",
  "modifiedDate": "2019-08-24T14:15:22Z",
  "reference": "84d0070ee4e44667b31371d8f8813947",
  "cancelList": [
    {
      "status": "processing",
      "amount": 4200,
      "ccy": 980,
      "createdDate": "2019-08-24T14:15:22Z",
      "modifiedDate": "2019-08-24T14:15:22Z",
      "approvalCode": "662476",
      "rrn": "060189181768",
      "extRef": "635ace02599849e981b2cd7a65f417fe"
    }
  ]
}'''
    monkeypatch.setattr(settings, "mono_token", TOKEN)
    monkeypatch.setattr(mono, "_key", None)
    monkeypatch.setattr(mono, "_call", lambda method, path, body=None: {"key": key})
    assert mono.verify(body, sign)
    assert not mono.verify(body.replace(b"4200", b"4201"), sign)
    assert not mono.verify(body, "not base64!") and not mono.verify(body, "")


async def test_mono_pay_returns_page_and_is_reused(client, clock, fake):
    """Review Focus 5: a second Pay while the invoice lives → the same pageUrl, no second invoice, promo held once."""
    order_id, inv = await pending(client, clock, fake, promo=True)
    o = await row(order_id)
    assert o.payment_status == "pending" and o.paid_at is None and o.departs_at is None and o.discount == Decimal("4.40")
    assert await status(client, order_id) == "payment_pending"
    for body in ({}, {"promoId": await promo_id()}, {"cardId": str(uuid.uuid4())}):
        r = await pay_mono(client, order_id, **body)
        assert r.status_code == 200 and r.json() == {"pageUrl": f"https://pay.mbnk.biz/{inv}"}
    assert len(fake.created) == 1 and await redemptions() == 1
    [p] = await mine(client, "mono")
    assert (p["kind"], p["status"], p["amountUsd"], p["amountUah"]) == ("payment", "created", 38.44, 1595.26)  # goods 18 + 22 − 4.40 + 2.84
    # the demo card cannot pay over a live invoice
    card = (await client.get("/api/cards")).json()[0]["id"]
    r = await pay(client, order_id, {"method": "card", "cardId": card})
    assert r.status_code == 409 and r.json()["message"] == "This order is being paid"
    assert (await row(order_id)).payment_status == "pending"
    r = await cancel(client, order_id)  # the cancel of an unpaid order says the same
    assert r.status_code == 409 and r.json()["message"] == "This order is being paid"


async def test_amount_in_kopiyky(client, clock, fake):
    clock.set(NOW)
    await setup(client, clock)
    order_id = await delivery_only_order(amount=10, taxes=2.34)  # total $12.34
    assert (await pay_mono(client, order_id)).status_code == 200
    [body] = fake.created
    assert body["amount"] == 51211 and body["ccy"] == 980  # 12.34 × 41.5 = 512.11 UAH
    assert body["merchantPaymInfo"]["reference"] == order_id
    assert body["redirectUrl"] == f"{settings.app_url}/order/{order_id}/paid"
    assert body["webHookUrl"] == f"{settings.app_url}/api/payments/mono/webhook"
    assert body["validity"] == payments.INVOICE_VALIDITY_S


async def test_webhook_bad_signature_400(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    data = invoice(inv, "success", 1)
    other = ec.generate_private_key(ec.SECP256R1())
    for r in (await webhook(client, fake, data, key=other), await webhook(client, fake, data, sign=False)):
        assert r.status_code == 400 and r.json()["message"] == "Invalid signature"
    body = json.dumps(data).encode()
    for bad in (fake.sign(body + b" "), "%%%", ""):  # signed other bytes, not base64, empty
        r = await client.post("/api/payments/mono/webhook", content=body,
                              headers={"content-type": "application/json", "X-Sign": bad})
        assert r.status_code == 400
    assert (await row(order_id)).payment_status == "pending"
    assert fake.calls.count("/api/merchant/pubkey") == 1  # a flood of bad signatures does not refetch the key


async def test_webhook_success_starts_flight_once(client, clock, fake, monkeypatch):
    order_id, inv = await pending(client, clock, fake, promo=True)
    starts = []
    real = flight.start
    monkeypatch.setattr(flight, "start", lambda o, now: (starts.append(now), real(o, now)))
    clock.set(NOW + timedelta(seconds=5))
    assert (await webhook(client, fake, invoice(inv, "success", 2, paymentInfo={"maskedPan": "444403******1902"}))).status_code == 200
    first = await row(order_id)
    assert first.payment_status == "paid" and first.paid_at == NOW + timedelta(seconds=5)
    assert first.departs_at == first.paid_at + timedelta(seconds=flight.HOLD_S)
    clock.advance(10)
    for t in (2, 3):  # the same webhook again (mono retries), then a later success
        assert (await webhook(client, fake, invoice(inv, "success", t))).status_code == 200
    again = await row(order_id)
    assert len(starts) == 1 and (again.paid_at, again.departs_at, again.events) == (first.paid_at, first.departs_at, first.events)
    assert first.drone_id and again.drone_id == first.drone_id  # the same drone, the same takeoff
    [p] = await mine(client, "mono")
    assert (p["status"], p["cardLast4"]) == ("success", "1902")
    assert await redemptions() == 1


async def test_webhook_out_of_order(client, clock, fake):
    """Review Focus 1: mono does not keep the order of webhooks; the newest modifiedDate wins."""
    order_id, inv = await pending(client, clock, fake)
    assert (await webhook(client, fake, invoice(inv, "success", 10))).status_code == 200
    for old in ("processing", "created", "failure"):
        assert (await webhook(client, fake, invoice(inv, old, 5))).status_code == 200
    o = await row(order_id)
    assert o.payment_status == "paid" and o.paid_at == NOW
    [p] = await mine(client, "mono")
    assert p["status"] == "success"


async def test_webhook_failure_unpaid_and_promo_released(client, clock, fake):
    order_id, inv = await pending(client, clock, fake, promo=True)
    assert await redemptions() == 1
    assert (await webhook(client, fake, invoice(inv, "failure", 3, failureReason="Неправильний CVV код"))).status_code == 200
    o = await row(order_id)
    assert (o.payment_status, o.discount, o.promo_id, o.paid_at) == ("unpaid", 0, None, None)
    assert await redemptions() == 0 and await status(client, order_id) == "awaiting_payment"
    [p] = await mine(client, "mono")
    assert p["status"] == "failure"
    # the order can be paid again: a new invoice, and the promo is free again
    r = await pay_mono(client, order_id, promoId=await promo_id())
    assert r.status_code == 200 and r.json()["pageUrl"].endswith("/p2_2")
    # a late webhook of the old invoice never touches the new one
    assert (await webhook(client, fake, invoice(inv, "expired", 9))).status_code == 200
    assert (await row(order_id)).payment_status == "pending" and await redemptions() == 1


async def test_expired_releases_too(client, clock, fake):
    order_id, inv = await pending(client, clock, fake, promo=True)
    assert (await webhook(client, fake, invoice(inv, "expired", 3))).status_code == 200
    assert (await row(order_id)).payment_status == "unpaid" and await redemptions() == 0


async def test_reversed_while_pending_cancels(client, clock, fake):
    """The success webhook was lost and mono reversed the payment (e.g. from mono's merchant page): cancelled, a
    refund on record, and reconcile() stops asking."""
    order_id, inv = await pending(client, clock, fake)
    clock.set(NOW + timedelta(seconds=5))  # the refund is newer than the payment: a fixed order in /api/payments
    assert (await webhook(client, fake, invoice(inv, "reversed", 5))).status_code == 200
    assert await status(client, order_id) == "cancelled"
    assert [(p["kind"], p["status"]) for p in await mine(client, "mono")] == [("refund", "success"), ("payment", "reversed")]
    clock.advance(600)
    await payments.reconcile()
    assert not any("status" in c for c in fake.calls)


async def test_odd_bodies_do_not_break(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    for data in (invoice(inv, None, 1), invoice(inv, "success", 1) | {"modifiedDate": "2026-12-15T12:00:02"}):
        assert (await webhook(client, fake, data)).status_code == 200
    assert (await row(order_id)).payment_status == "paid"


async def test_no_date_after_a_dated_event_is_ignored(client, clock, fake):
    """Once mono's time is known, an event without one cannot be placed in order: it changes nothing."""
    order_id, inv = await paid(client, clock, fake)
    for date in (None, "not a date"):
        assert (await webhook(client, fake, invoice(inv, "processing", 0) | {"modifiedDate": date})).status_code == 200
    [p] = await mine(client, "mono")
    assert p["status"] == "success" and (await row(order_id)).payment_status == "paid"
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200  # the payment is still found as "success"


async def test_unknown_invoice_is_ignored(client, clock, fake):
    order_id, _ = await pending(client, clock, fake)
    assert (await webhook(client, fake, invoice("p2_other", "success", 1))).status_code == 200
    assert (await webhook(client, fake, {"no": "invoice"})).status_code == 200
    assert (await webhook(client, fake, ["not", "an", "object"])).status_code == 200
    assert (await row(order_id)).payment_status == "pending"


async def test_key_rotation_refetch_once(client, clock, fake, monkeypatch):
    order_id, inv = await pending(client, clock, fake)
    old = ec.generate_private_key(ec.SECP256R1()).public_key()
    monkeypatch.setattr(mono, "_key", (old, -math.inf))  # cached before mono rotated its key
    assert (await webhook(client, fake, invoice(inv, "processing", 1))).status_code == 200
    assert fake.calls.count("/api/merchant/pubkey") == 1
    assert (await webhook(client, fake, invoice(inv, "success", 2))).status_code == 200
    assert fake.calls.count("/api/merchant/pubkey") == 1 and (await row(order_id)).payment_status == "paid"


async def test_webhook_when_mono_is_down_503(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    fake.fail.add("/api/merchant/pubkey")
    r = await webhook(client, fake, invoice(inv, "success", 1))
    assert r.status_code == 503  # not 200: mono retries the webhook
    assert (await row(order_id)).payment_status == "pending"


async def test_cancel_via_mono(client, clock, fake):
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    r = await cancel(client, order_id)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelling" and r.json()["eta"] is None
    [c] = fake.cancels
    refund, payment = await mine(client, "mono")
    assert c == {"invoiceId": inv, "extRef": refund["id"]}
    assert (refund["kind"], refund["status"], refund["amountUsd"], refund["amountUah"]) == \
        ("refund", "processing", payment["amountUsd"], payment["amountUah"])
    assert (await cancel(client, order_id)).status_code == 409 and len(fake.cancels) == 1
    clock.set(DEP + timedelta(seconds=5))  # past departure: still no flight
    assert (await client.get(f"/api/orders/{order_id}/tracking")).status_code == 409
    item = {"extRef": refund["id"], "status": "success", "createdDate": at(20), "modifiedDate": at(25)}
    assert (await webhook(client, fake, invoice(inv, "reversed", 25, cancelList=[item]))).status_code == 200
    assert await status(client, order_id) == "cancelled"
    refund, payment = await mine(client, "mono")
    assert (refund["status"], payment["status"]) == ("success", "reversed")
    for t in (24, 30):  # an older success and a later repeat change nothing
        await webhook(client, fake, invoice(inv, "success" if t == 24 else "reversed", t))
    assert await status(client, order_id) == "cancelled" and len(await mine(client, "mono")) == 2


async def test_waiting_order_cancelled_2_min_after_payment(client, clock, fake, monkeypatch):
    """The only drone is busy: the mono order waits, and is cancelled with a full refund 2 minutes after payment."""
    monkeypatch.setattr(settings, "fleet_size", 1)
    order_id, inv = await pending(client, clock, fake)
    card = (await client.get("/api/cards")).json()[0]["id"]
    busy = await delivery_only_order()
    assert (await pay(client, busy, {"cardId": card})).json()["drone"] == "DX-01"
    assert (await webhook(client, fake, invoice(inv, "success", 1))).status_code == 200
    o = await row(order_id)
    assert o.drone_id == (await row(busy)).drone_id and o.departs_at > DEP + timedelta(minutes=2)
    clock.set(NOW + timedelta(minutes=2))
    r = await cancel(client, order_id)
    assert r.status_code == 200 and r.json()["status"] == "cancelling", r.text
    refund, payment = await mine(client, "mono")
    assert fake.cancels == [{"invoiceId": inv, "extRef": refund["id"]}] and refund["amountUah"] == payment["amountUah"]


async def test_cancel_mono_error_keeps_order(client, clock, fake):
    order_id, _ = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    fake.fail.add("/api/merchant/invoice/cancel")
    r = await cancel(client, order_id)
    assert r.status_code == 502 and r.json()["message"] == "Could not cancel, try again"
    fake.fail.clear()
    fake.cancel_status = "failure"  # mono says no at once
    r = await cancel(client, order_id)
    assert r.status_code == 502 and r.json()["message"] == "Could not cancel, try again"
    fake.cancel_answer = ["not", "an", "object"]  # an odd answer: 502 too, never 500
    r = await cancel(client, order_id)
    assert r.status_code == 502 and r.json()["message"] == "Could not cancel, try again"
    assert (await row(order_id)).payment_status == "paid" and [p["kind"] for p in await mine(client, "mono")] == ["payment"]
    clock.set(DEP + timedelta(seconds=1))
    assert (await client.get(f"/api/orders/{order_id}/tracking")).json()["stage"] == "sent"


async def test_refund_failed_kept_cancelled(client, clock, fake):
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    [refund, _] = await mine(client, "mono")
    item = {"extRef": refund["id"], "status": "failure", "createdDate": at(20), "modifiedDate": at(21)}
    assert (await webhook(client, fake, invoice(inv, "success", 1, cancelList=[item]))).status_code == 200
    assert await status(client, order_id) == "cancelled"
    refund, payment = await mine(client, "mono")
    assert (refund["kind"], refund["status"], payment["status"]) == ("refund", "failure", "success")
    clock.set(DEP + timedelta(days=1))  # never flies, never delivered
    assert await status(client, order_id) == "cancelled"


@pytest.mark.parametrize("first,then", [("processing", "reversed"), ("reversed", "processing"), ("success", "hold")])
async def test_confirmed_refund_is_final(client, clock, fake, first, then):
    """#148: while refunding mono sends other invoice statuses; once cancelList (or reversed) confirms the refund the
    payment is Refunded, and newer webhooks never bring it back to Pending or Paid."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    [refund, _] = await mine(client, "mono")
    item = {"extRef": refund["id"], "status": "success", "createdDate": at(20), "modifiedDate": at(25)}
    for t, s in ((25, first), (30, then), (35, "success"), (40, "processing")):
        assert (await webhook(client, fake, invoice(inv, s, t, cancelList=[item]))).status_code == 200
        refund, payment = await mine(client, "mono")
        assert (refund["status"], payment["status"]) == ("success", "reversed"), (t, s)
    assert await status(client, order_id) == "cancelled"


async def test_reconcile_confirms_refund_while_cancelling(client, clock, fake):
    """#148 when the webhooks were lost: reconcile() asks mono while the order is still cancelling; an in-between status
    with cancelList success → Refunded, and a newer in-between answer does not bring it back."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    [refund, _] = await mine(client, "mono")
    item = {"extRef": refund["id"], "status": "success", "createdDate": at(20), "modifiedDate": at(25)}
    fake.status[inv] = invoice(inv, "processing", 25, cancelList=[item])
    clock.advance(600)
    await payments.reconcile()
    assert sum("status" in c for c in fake.calls) == 1 and await status(client, order_id) == "cancelled"
    assert [p["status"] for p in await mine(client, "mono")] == ["success", "reversed"]
    fake.status[inv] = invoice(inv, "hold", 30, cancelList=[item])
    clock.advance(600)
    await payments.reconcile()  # cancelled: not asked again
    async with session_factory() as s:  # asked anyway (as the payment check would): the newer answer changes nothing
        await payments.refresh(s, inv)
    assert sum("status" in c for c in fake.calls) == 2
    assert [p["status"] for p in await mine(client, "mono")] == ["success", "reversed"]


async def test_failed_refund_keeps_payment_paid(client, clock, fake):
    """#148: a refund mono refused leaves the payment Paid, whatever in-between status comes later."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    [refund, _] = await mine(client, "mono")
    item = {"extRef": refund["id"], "status": "failure", "createdDate": at(20), "modifiedDate": at(21)}
    for t, s in ((21, "processing"), (30, "success"), (35, "hold")):
        assert (await webhook(client, fake, invoice(inv, s, t, cancelList=[item]))).status_code == 200
        refund, payment = await mine(client, "mono")
        assert (refund["status"], payment["status"]) == ("failure", "success"), (t, s)


async def test_migration_0009_fixes_refunded_payments(client, clock, fake):
    """Rows written before #148: a mono payment left in between although its refund succeeded → reversed."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    assert (await cancel(client, order_id)).status_code == 200
    failed_id = await delivery_only_order()  # its refund was refused: the payment stays as mono said
    inv2 = (await pay_mono(client, failed_id)).json()["pageUrl"].rsplit("/", 1)[1]
    assert (await webhook(client, fake, invoice(inv2, "success", 1))).status_code == 200
    assert (await cancel(client, failed_id)).status_code == 200
    async with session_factory() as s:
        rows = (await s.scalars(select(Payment).where(Payment.provider == "mono"))).all()
        for p in rows:
            if p.kind == "refund":
                p.status = "success" if str(p.order_id) == order_id else "failure"
            else:
                p.status = "processing"
        await s.commit()
    await engine.dispose()
    for step, to in (("downgrade", "0008"), ("upgrade", "head")):
        subprocess.run([sys.executable, "-m", "alembic", step, to], cwd=BACKEND, check=True)
    await engine.dispose()
    async with session_factory() as s:
        got = {(str(p.order_id), p.kind): p.status for p in await s.scalars(select(Payment))}
    assert got[(order_id, "payment")] == "reversed" and got[(failed_id, "payment")] == "processing"


async def test_cancel_paid_without_transaction_409(client, clock):
    """An order paid by M4.1 code in the last seconds before M4.2 has no transaction: 409, not 500."""
    clock.set(NOW)
    await setup(client, clock)
    [order_id] = await add_orders(1, start=NOW, tag="OLD")
    async with session_factory() as s:
        o = await s.get(Order, uuid.UUID(order_id))
        o.departs_at = NOW + timedelta(seconds=flight.HOLD_S)
        await s.commit()
    r = await cancel(client, order_id)
    assert r.status_code == 409 and r.json()["message"] == "This order cannot be cancelled"
    assert (await row(order_id)).payment_status == "paid"


async def test_payment_check(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    check = lambda oid=order_id: client.post(f"/api/orders/{oid}/payment/check")  # noqa: E731
    fake.status[inv] = invoice(inv, "success", 3)
    clock.set(NOW + timedelta(seconds=14))
    r = await check()
    assert r.status_code == 200 and r.json()["status"] == "payment_pending"
    assert not any("status" in c for c in fake.calls)  # under 15 s: the webhook may still come
    clock.set(NOW + timedelta(seconds=15))
    r = await check()
    assert r.json()["status"] == "in_progress" and (await row(order_id)).paid_at == NOW + timedelta(seconds=15)
    r = await check()  # paid: mono is not asked again
    assert r.status_code == 200 and sum("status" in c for c in fake.calls) == 1
    await register(client, "stranger@gmail.com")
    assert (await check()).status_code == 404


async def test_payment_check_throttled_and_mono_down(client, clock, fake):
    order_id, inv = await pending(client, clock, fake)
    fake.status[inv] = invoice(inv, "created", 0)
    clock.set(NOW + timedelta(seconds=20))
    for _ in range(3):  # one question to mono per 15 s, however often the page asks
        assert (await client.post(f"/api/orders/{order_id}/payment/check")).status_code == 200
    assert sum("status" in c for c in fake.calls) == 1
    clock.advance(15)
    fake.fail.add("/api/merchant/invoice/status")
    r = await client.post(f"/api/orders/{order_id}/payment/check")
    assert r.status_code == 200 and r.json()["status"] == "payment_pending"


async def test_reconcile_picks_stuck_pending(client, clock, fake, caplog):
    order_id, inv = await pending(client, clock, fake)
    cancelling_id = await delivery_only_order()
    r = await pay_mono(client, cancelling_id)
    inv2 = r.json()["pageUrl"].rsplit("/", 1)[1]
    await webhook(client, fake, invoice(inv2, "success", 1))
    clock.set(NOW + timedelta(seconds=10))
    assert (await cancel(client, cancelling_id)).status_code == 200
    [refund] = [p for p in await mine(client, "mono") if p["kind"] == "refund"]
    fake.status[inv] = invoice(inv, "success", 30)
    fake.status[inv2] = invoice(inv2, "reversed", 40,
                                cancelList=[{"extRef": refund["id"], "status": "success", "createdDate": at(10), "modifiedDate": at(40)}])
    clock.set(NOW + timedelta(seconds=59))
    await payments.reconcile()
    assert not any("status" in c for c in fake.calls)  # under a minute: not yet
    clock.set(NOW + timedelta(seconds=71))
    await payments.reconcile()
    assert await status(client, order_id) == "in_progress"
    assert await status(client, cancelling_id) == "cancelled"
    # mono down: logged without the token or mono's answer, and nothing breaks
    order3 = await delivery_only_order()
    inv3 = (await pay_mono(client, order3)).json()["pageUrl"].rsplit("/", 1)[1]
    fake.status[inv3] = invoice(inv3, "success", 1)
    fake.fail.add("/api/merchant/invoice/status")
    clock.advance(120)
    with caplog.at_level(logging.INFO, logger="app"):
        await payments.reconcile()
    assert "mono" in caplog.text and TOKEN not in caplog.text and "success" not in caplog.text
    assert (await row(order3)).payment_status == "pending"


def asked(fake) -> int:
    return sum("status" in c for c in fake.calls)


async def refunded_once(client, order_id):
    """Cancelled, one refund that succeeded, the payment reversed."""
    assert await status(client, order_id) == "cancelled"
    assert [(p["kind"], p["status"]) for p in await mine(client, "mono")] == [("refund", "success"), ("payment", "reversed")]


@pytest.mark.parametrize("answer", ["reversed", "full_cancel"])
async def test_reconcile_finds_refund_of_paid_order(client, clock, fake, answer):
    """#184: mono refunded a paid order and no webhook came (reversed from mono's merchant page, or the API died
    between mono's cancel and our commit, so there is no refund row of ours): reconcile() asks and cancels it."""
    order_id, inv = await paid(client, clock, fake)
    full = {"extRef": "not-ours", "status": "success", "amount": fake.created[0]["amount"],
            "createdDate": at(20), "modifiedDate": at(25)}
    fake.status[inv] = (invoice(inv, "reversed", 25) if answer == "reversed"
                        else invoice(inv, "success", 25, cancelList=[full]))
    clock.set(NOW + timedelta(seconds=payments.PAID_CHECK_AFTER_S - 1))
    await payments.reconcile()
    assert asked(fake) == 0  # paid less than 10 minutes ago: not yet
    clock.set(NOW + timedelta(seconds=payments.PAID_CHECK_AFTER_S))
    await payments.reconcile()
    assert asked(fake) == 1
    await refunded_once(client, order_id)
    clock.advance(3600)
    await payments.reconcile()  # cancelled: not asked again
    assert asked(fake) == 1
    assert (await webhook(client, fake, fake.status[inv] | {"modifiedDate": at(30)})).status_code == 200
    await refunded_once(client, order_id)  # a later webhook adds no second refund


@pytest.mark.parametrize("amount", ["less", None])
async def test_partial_cancel_of_paid_order_changes_nothing(client, clock, fake, amount):
    order_id, inv = await paid(client, clock, fake)
    item = {"extRef": "not-ours", "status": "success", "createdDate": at(20), "modifiedDate": at(25)}
    if amount:
        item["amount"] = fake.created[0]["amount"] - 1
    fake.status[inv] = invoice(inv, "success", 25, cancelList=[item])
    clock.set(NOW + timedelta(seconds=payments.PAID_CHECK_AFTER_S))
    await payments.reconcile()
    assert asked(fake) == 1 and (await row(order_id)).payment_status == "paid"
    assert [p["kind"] for p in await mine(client, "mono")] == ["payment"]


async def test_reversed_webhook_for_paid_order(client, clock, fake):
    """#184: a signed reversed webhook for a paid order we never cancelled: cancelled, one refund; repeats add none."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(NOW + timedelta(seconds=5))
    for t in (5, 6):
        assert (await webhook(client, fake, invoice(inv, "reversed", t))).status_code == 200
        await refunded_once(client, order_id)


async def test_paid_order_asked_every_10_min_for_a_day(client, clock, fake):
    order_id, inv = await paid(client, clock, fake)
    fake.status[inv] = invoice(inv, "success", 1)
    for minutes, total in ((10, 1), (19, 1), (20, 2), (24 * 60 - 1, 3), (24 * 60 + 1, 3)):
        clock.set(NOW + timedelta(minutes=minutes))
        await payments.reconcile()
        assert asked(fake) == total, minutes
    assert (await row(order_id)).payment_status == "paid"


async def test_mono_disabled_503(client, clock, monkeypatch):
    order_id, _ = await setup(client, clock)
    monkeypatch.setattr(settings, "mono_token", "")
    r = await pay_mono(client, order_id)
    assert r.status_code == 503 and r.json()["message"] == "Payments are not available"
    assert (await row(order_id)).payment_status == "unpaid"


async def test_create_invoice_error_502(client, clock, fake, caplog):
    order_id, _ = await setup(client, clock)
    fake.fail.add("/api/merchant/invoice/create")
    with caplog.at_level(logging.INFO, logger="app"):
        r = await pay_mono(client, order_id, promoId=await promo_id())
    assert r.status_code == 502 and r.json()["message"] == "Could not start the payment, try again"
    assert (await row(order_id)).payment_status == "unpaid" and await redemptions() == 0
    assert TOKEN not in caplog.text


async def test_invoice_rate_limit(client, clock, fake):
    first, _ = await setup(client, clock)
    orders = [first] + [await delivery_only_order() for _ in range(10)]
    for o in orders[:10]:
        assert (await pay_mono(client, o)).status_code == 200
    r = await pay_mono(client, orders[10])
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert (await pay_mono(client, first)).status_code == 200  # the live invoice is still given back
    assert len(fake.created) == 10
    card = (await client.get("/api/cards")).json()[0]["id"]
    for o in [orders[10]] + [await delivery_only_order() for _ in range(9)]:  # the card limit is its own counter
        assert (await pay(client, o, {"cardId": card})).status_code == 200
    assert (await pay(client, await delivery_only_order(), {"cardId": card})).json()["code"] == "demo_card"
    assert (await pay_mono(client, await delivery_only_order())).json()["code"] == "mono_invoice"


def test_mono_call_never_leaks(monkeypatch):
    """The real HTTP call: an error says only its type — no token, URL or mono's answer."""
    monkeypatch.setattr(settings, "mono_token", TOKEN)
    monkeypatch.setattr(settings, "mono_api_url", "http://127.0.0.1:9")  # nothing listens there
    with pytest.raises(mono.MonoError) as e:
        mono.invoice_status("p2_1")
    assert str(e.value) in ("URLError", "ConnectionRefusedError", "TimeoutError") and e.value.__cause__ is None
    assert e.value.__suppress_context__


# Two really parallel database sessions (review of #143): the row lock, not luck, keeps these right.

async def test_parallel_success_webhooks_start_once(client, clock, fake, monkeypatch):
    order_id, inv = await pending(client, clock, fake)
    starts = []
    real = flight.start
    monkeypatch.setattr(flight, "start", lambda o, now: (starts.append(now), real(o, now)))

    async def apply(t):
        async with session_factory() as s:
            await payments.apply_mono(s, invoice(inv, "success", t))
            await s.commit()

    await asyncio.gather(apply(1), apply(2), apply(3))
    assert len(starts) == 1 and (await row(order_id)).payment_status == "paid"


async def test_cancel_and_reversed_webhook_in_parallel(client, clock, fake):
    """The webhook comes while cancel still waits for mono: it waits for the row lock and sees "cancelling"."""
    order_id, inv = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    fake.cancel_delay = 0.5

    async def reversed_meanwhile():
        await asyncio.sleep(0.2)
        async with session_factory() as s:
            await payments.apply_mono(s, invoice(inv, "reversed", 20))
            await s.commit()

    r, _ = await asyncio.gather(cancel(client, order_id), reversed_meanwhile())
    assert r.status_code == 200
    async with session_factory() as s:
        refunds = (await s.scalars(select(Payment).where(Payment.kind == "refund"))).all()
    assert [p.status for p in refunds] == ["success"] and (await row(order_id)).payment_status == "cancelled"


async def test_parallel_cancels_call_mono_once(client, clock, fake):
    order_id, _ = await paid(client, clock, fake)
    clock.set(DEP - timedelta(seconds=1))
    fake.cancel_delay = 0.2
    codes = sorted(r.status_code for r in await asyncio.gather(cancel(client, order_id), cancel(client, order_id)))
    assert codes == [200, 409] and len(fake.cancels) == 1
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Payment).where(Payment.kind == "refund")) == 1


async def test_promo_of_another_shop_no_invoice(client, clock, fake):
    """#242: refused before mono is asked for anything; the order stays unpaid and payable."""
    order_id, _ = await setup(client, clock)  # an American Eagle order
    r = await pay_mono(client, order_id, promoId=await promo_id(shop="Samsung Service Center"))
    assert r.status_code == 422, r.text
    assert r.json() == {"message": "This promo is for another shop", "field": "promoId", "code": None}
    assert fake.calls == [] and fake.created == []
    o = await row(order_id)
    assert (o.payment_status, o.discount, o.promo_id) == ("unpaid", 0, None) and await redemptions() == 0
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Payment).where(Payment.order_id == o.id)) == 0
    assert (await pay_mono(client, order_id, promoId=await promo_id())).status_code == 200 and len(fake.created) == 1


async def test_order_rate_gives_the_invoice_amount(client, clock, fake):
    """The sheet shows ₴ computed in the browser from the order (amount, taxes, promo %) and `uahPerUsd`, in integer
    cents with the discount rounded half up like the server's Decimal; those kopiyky must be the ones mono is asked for,
    ties included (DXL 5 % on $11.30 is exactly half a cent: $0.565)."""
    clock.set(NOW)
    await setup(client, clock)
    for amount, taxes, promo, percent in [(10, 2.35, None, 0), (22, 2.84, ("-20% on delivery", "American Eagle"), 20),
                                          (11.30, 1.00, ("-5% on delivery", "DXL"), 5)]:
        order_id = await delivery_only_order(amount=amount, taxes=taxes, shop=promo[1] if promo else "DXL")  # the promo's shop
        o = (await client.get(f"/api/orders/{order_id}")).json()
        assert o["uahPerUsd"] == "41.5"
        ac = round(o["amount"] * 100)
        total = ac - (2 * ac * percent + 100) // 200 + round(o["taxes"] * 100)  # half-up, as the browser does
        num, den = 415, 10  # "41.5" as the browser splits it
        kop = (2 * total * num + den) // (2 * den)
        r = await pay_mono(client, order_id, **({"promoId": await promo_id(*promo)} if promo else {}))
        assert r.status_code == 200, r.text
        assert fake.created[-1]["amount"] == kop
        await webhook(client, fake, invoice(r.json()["pageUrl"].rsplit("/", 1)[1], "failure", 1))  # frees the promo for the next


# M5c.2, account deletion. One block at the end of the file, so parallel additions above merge cleanly.

async def test_webhook_for_deleted_account_creates_nothing(client, clock, fake):
    """Review Focus 2: a late signed webhook for an invoice of a deleted account gets the usual 200, nothing is created."""
    from test_me import add_order, delete_me, user_id
    clock.set(NOW)
    await register(client)  # a fresh account, not the seeded one
    uid = await user_id()
    order = await add_order(uid)
    r = await pay_mono(client, str(order.id))
    assert r.status_code == 200, r.text
    inv = r.json()["pageUrl"].rsplit("/", 1)[1]
    assert (await webhook(client, fake, invoice(inv, "expired", 1))).status_code == 200
    assert (await delete_me(client)).status_code == 204
    for status, t in (("success", 2), ("reversed", 3)):
        r = await webhook(client, fake, invoice(inv, status, t))
        assert r.status_code == 200 and r.json() == {"ok": True}
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Order).where(Order.user_id == uid)) == 0
        assert await s.scalar(select(func.count()).select_from(Payment).where(Payment.user_id == uid)) == 0


# --- M5c.4: the address of an unpaid order changes; mono never takes a price the user did not see ---

async def test_mono_pay_with_old_version_creates_no_invoice(client, clock, fake):
    from test_orders import BATTERY, patch_address
    order_id, _ = await setup(client, clock)
    assert (await patch_address(client, order_id, BATTERY, 1)).status_code == 200
    r = await pay_mono(client, order_id, version=1, promoId=await promo_id())
    assert r.status_code == 409 and r.json() == {
        "message": "The order has changed. Check the new price.", "field": None, "code": "order_changed"}
    assert fake.created == [] and "/api/merchant/invoice/create" not in fake.calls
    assert (await row(order_id)).payment_status == "unpaid" and await redemptions() == 0
    assert (await pay_mono(client, order_id, version=2)).status_code == 200 and len(fake.created) == 1


async def test_address_change_while_mono_takes_the_money_is_refused(client, clock, fake):
    from test_orders import BATTERY, patch_address
    order_id, _ = await pending(client, clock, fake)
    r = await patch_address(client, order_id, BATTERY, 1)
    assert r.status_code == 409 and r.json()["message"] == "This order is being paid"
    assert (await row(order_id)).address != BATTERY["label"]


async def test_address_change_while_mono_creates_the_invoice_waits_and_is_refused(client, clock, fake, monkeypatch):
    """Review Focus 4: pay holds the row lock while mono creates the invoice; a change from another tab waits for it,
    then sees the payment under way. The invoice is for the price the user saw. Events, not sleeps, order the steps."""
    from test_orders import BATTERY, patch_address
    order_id, _ = await setup(client, clock)
    seen = await row(order_id)
    real, loop = fake.__call__, asyncio.get_running_loop()
    entered, release = asyncio.Event(), asyncio.Event()

    def held(method, path, body=None):  # runs in a worker thread, like the real HTTP call
        if path == "/api/merchant/invoice/create":
            loop.call_soon_threadsafe(entered.set)
            asyncio.run_coroutine_threadsafe(release.wait(), loop).result(timeout=10)
        return real(method, path, body)

    monkeypatch.setattr(mono, "_call", held)
    paying = asyncio.create_task(pay_mono(client, order_id, version=1))
    await asyncio.wait_for(entered.wait(), 10)  # pay holds the row lock now
    changing = asyncio.create_task(patch_address(client, order_id, BATTERY, 1))
    await asyncio.sleep(0.2)
    assert not changing.done()  # waits for the row lock
    release.set()
    paid_r, changed = await paying, await changing
    assert paid_r.status_code == 200, paid_r.text
    assert (changed.status_code, changed.json()["message"]) == (409, "This order is being paid")
    o = await row(order_id)
    assert (o.payment_status, o.address, o.amount, o.version) == ("pending", seen.address, seen.amount, 1)
    assert len(fake.created) == 1 and fake.created[0]["amount"] == payments.uah_kop(payments.total_usd(seen))


@pytest.mark.parametrize("end", ["failure", "expired"])
async def test_pending_order_holds_past_held_until_and_a_closed_invoice_gives_back(client, clock, fake, end):
    """M6b: an open invoice holds the goods with no time bound of its own; a Pay over it does not re-arm the hold
    and a cancel is refused. mono's failure or expiry gives the goods back."""
    from app.seed import seed_catalog
    from test_cart import PARA10, add, rows
    from test_checkout import checkout, never_oversold, set_stock
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    clock.set(NOW)
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=1)
    await register(client, "a@x.io")
    await add(client, para)
    order_id = (await checkout(client)).json()["id"]
    r = await pay_mono(client, order_id)
    assert r.status_code == 200, r.text
    inv = r.json()["pageUrl"].rsplit("/", 1)[1]
    held = (await row(order_id)).held_until
    r = await cancel(client, order_id)
    assert (r.status_code, r.json()["message"]) == (409, "This order is being paid")
    clock.set(held + timedelta(minutes=5))
    assert (await pay_mono(client, order_id)).json()["pageUrl"].endswith(inv)
    assert (await row(order_id)).held_until == held  # pending: no re-arm
    await register(client, "b@x.io")
    await add(client, para)
    assert (await checkout(client)).status_code == 409  # still held by the open invoice
    assert (await webhook(client, fake, invoice(inv, end, 3))).status_code == 200
    assert (await checkout(client)).status_code == 201
    await never_oversold()


async def test_no_shelf_lock_while_mono_creates_the_invoice(client, clock, fake, monkeypatch):
    """M6b: the re-arm commits before mono is called, so another user's checkout of the same shelf row does not wait
    for mono. Events, not sleeps, order the steps."""
    from app.seed import seed_catalog
    from test_cart import PARA10, add, rows
    from test_checkout import checkout, never_oversold, set_stock
    from test_me import other_client
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    clock.set(NOW)
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=2)
    await register(client, "a@x.io")
    await add(client, para)
    order_id = (await checkout(client)).json()["id"]
    real, loop = fake.__call__, asyncio.get_running_loop()
    entered, release = asyncio.Event(), asyncio.Event()

    def held(method, path, body=None):  # runs in a worker thread, like the real HTTP call
        if path == "/api/merchant/invoice/create":
            loop.call_soon_threadsafe(entered.set)
            asyncio.run_coroutine_threadsafe(release.wait(), loop).result(timeout=10)
        return real(method, path, body)

    monkeypatch.setattr(mono, "_call", held)
    paying = asyncio.create_task(pay_mono(client, order_id))
    await asyncio.wait_for(entered.wait(), 10)  # mono is being called now
    async with other_client() as b:
        await register(b, "b@x.io")
        await add(b, para)
        r = await asyncio.wait_for(checkout(b), 5)  # would wait for the shelf lock if pay held it
        assert r.status_code == 201, r.text
    release.set()
    assert (await paying).status_code == 200
    await never_oversold()


async def expired_in_the_gap(client, clock, fake):
    """The last pack in a pending mono order whose hold is over; returns (order_id, gap). gap() is what lands between
    a payment's re-arm decision and its own order lock: the invoice expires (webhook) and another user checks out."""
    from app.seed import seed_catalog
    from test_cart import PARA10, add, rows
    from test_checkout import checkout, set_stock
    from test_me import other_client
    async with session_factory() as s, s.begin():
        await seed_catalog(s)
    clock.set(NOW)
    [para] = await rows(*PARA10)
    await set_stock(para, quantity=1)
    await register(client, "a@x.io")
    card = (await client.post("/api/cards", json={"holder": "A B", "brand": "visa", "last4": "4242", "exp": "09/30"})).json()["id"]
    await add(client, para)
    order_id = (await checkout(client)).json()["id"]
    r = await pay_mono(client, order_id)
    inv = r.json()["pageUrl"].rsplit("/", 1)[1]
    clock.set((await row(order_id)).held_until + timedelta(minutes=1))

    async def gap():
        async with other_client() as b:
            assert (await webhook(b, fake, invoice(inv, "expired", 3))).status_code == 200
            await register(b, "b@x.io")
            await add(b, para)
            assert (await checkout(b)).status_code == 201
    return order_id, card, gap


async def test_card_payment_after_an_invoice_expired_in_its_gap_is_refused(client, clock, fake, monkeypatch):
    """Review of #272: the re-arm saw `pending` and did nothing; the invoice expired and another user took the pack
    before the payment's own lock. The payment must not go through on goods it no longer holds."""
    from app import order_actions
    from test_checkout import never_oversold
    order_id, card, gap = await expired_in_the_gap(client, clock, fake)
    real = order_actions.rearm

    async def rearm_then_gap(*a):
        result = await real(*a)
        await gap()
        return result
    monkeypatch.setattr(order_actions, "rearm", rearm_then_gap)
    r = await pay(client, order_id, {"method": "card", "cardId": card})
    assert r.status_code == 409 and r.json()["code"] == "order_changed", r.text
    assert r.json()["message"] == "The payment page expired. Check the order and press Pay again."
    assert (await row(order_id)).payment_status == "unpaid"
    await never_oversold()


async def test_mono_payment_after_an_invoice_expired_in_its_gap_is_refused(client, clock, fake, monkeypatch):
    """The same for mono: the unlocked read saw `pending` (no re-arm), the invoice expired and the pack went to
    another user before the locked read. No new invoice on goods the order no longer holds."""
    from app.routers import orders as orders_router
    from test_checkout import never_oversold
    order_id, _card, gap = await expired_in_the_gap(client, clock, fake)
    real, seen = orders_router.own, []

    async def own_then_gap(db, oid, user, lock=False):
        o = await real(db, oid, user, lock)
        if not lock and not seen:  # pay_mono's first, unlocked read
            seen.append(o.payment_status)
            await gap()
        return o
    monkeypatch.setattr(orders_router, "own", own_then_gap)
    r = await pay_mono(client, order_id)
    assert seen == ["pending"]
    assert r.status_code == 409 and r.json()["code"] == "order_changed", r.text
    assert r.json()["message"] == "The payment page expired. Check the order and press Pay again."
    assert len(fake.created) == 1 and (await row(order_id)).payment_status == "unpaid"
    await never_oversold()
