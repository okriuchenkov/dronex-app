import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app import flight
from app.db import session_factory
from app.models import Order, Payment, Promo, PromoRedemption, Shop, User
from app.geo import distance_km, flight_seconds
from app.seed import DEMO_EMAIL
from app.seed_data import ADDRESS, SHOPS
from app.settings import settings

from test_auth import post
from test_cards import CARD, add, register
from test_orders import signed_in

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
NO_ID = str(uuid.uuid4())
_c, _a, _lng, _lat = SHOPS["American Eagle"]
SEEDED_S = flight_seconds(distance_km((_lng, _lat), ADDRESS[1:]), settings.flight_scale)  # FD554385773PW's real flight


async def setup(client, clock):
    clock.set(NOW)
    await signed_in(client)
    card = (await client.get("/api/cards")).json()[0]["id"]
    order = (await client.get("/api/orders", params={"status": "awaiting_payment"})).json()[0]
    assert order["amount"] == 22
    return order["id"], card


async def promo_id(title="-20% on delivery", shop="American Eagle"):  # the shop of Julia's unpaid order
    async with session_factory() as s:
        return str(await s.scalar(select(Promo.id).join(Shop).where(Shop.name == shop, Promo.title == title)))


async def new_order(amount=22, taxes=2.84, shop="DXL", email=DEMO_EMAIL):
    """Another unpaid order (the demo's by default)."""
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == email))
        shop = await s.scalar(select(Shop).where(Shop.name == shop))
        o = Order(user_id=user.id, shop_id=shop.id, tracking_number=f"T{uuid.uuid4().hex[:10]}", address="a",
                  lng=0, lat=0, amount=amount, taxes=taxes, discount=0, route=[[0, 0], [1, 1]], duration_s=600)
        s.add(o)
        await s.commit()
        return str(o.id)


async def row(order_id):
    async with session_factory() as s:
        return await s.get(Order, uuid.UUID(order_id))


async def redemptions():
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(PromoRedemption))


def pay(client, order_id, body):
    return post(client, f"/api/orders/{order_id}/pay", body)


async def test_requires_login(client):
    assert (await pay(client, NO_ID, {"cardId": NO_ID})).status_code == 401


async def test_pay_starts_flight_and_ignores_client_fields(client, clock):
    order_id, card = await setup(client, clock)
    r = await pay(client, order_id, {"cardId": card, "amount": 0.01, "discount": 21, "status": "delivered",
                                     "paidAt": "2020-01-01T00:00:00Z", "durationS": 1, "departsAt": "2020-01-01T00:00:00Z",
                                     "delayS": 0, "events": [], "paymentStatus": "paid"})
    o = r.json()
    assert r.status_code == 200, r.text
    assert o["status"] == "in_progress" and o["amount"] == 22 and o["discount"] == 0 and o["taxes"] == 2.84
    assert datetime.fromisoformat(o["paidAt"]) == NOW
    db = await row(order_id)
    assert db.paid_at == NOW and db.duration_s == SEEDED_S and db.promo_id is None  # the client's durationS: ignored
    assert db.departs_at == NOW + timedelta(seconds=flight.HOLD_S) and (db.delay_s, db.events) == flight.plan(db.id, db.duration_s)
    assert datetime.fromisoformat(o["eta"]) == db.departs_at + timedelta(seconds=db.duration_s)  # no event yet

    clock.advance(flight.HOLD_S + db.duration_s + db.delay_s - 1)
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "in_progress"
    clock.advance(1)
    assert (await client.get(f"/api/orders/{order_id}")).json()["status"] == "delivered"


async def test_paying_twice_is_409_and_keeps_paid_at(client, clock):
    order_id, card = await setup(client, clock)
    assert (await pay(client, order_id, {"cardId": card})).status_code == 200
    clock.advance(60)
    r = await pay(client, order_id, {"cardId": card, "promoId": await promo_id()})
    assert r.status_code == 409 and r.json() == {"message": "This order has already been paid", "field": None, "code": None}
    db = await row(order_id)
    assert db.paid_at == NOW and db.discount == 0 and await redemptions() == 0


async def test_promo_discount_on_amount_only(client, clock):
    order_id, card = await setup(client, clock)
    promo = await promo_id()
    o = (await pay(client, order_id, {"cardId": card, "promoId": promo})).json()
    assert (o["amount"], o["discount"], o["taxes"]) == (22, 4.40, 2.84)
    db = await row(order_id)
    assert db.discount == Decimal("4.40") and str(db.promo_id) == promo


async def test_discount_rounds_half_up(client, clock):
    _, card = await setup(client, clock)
    order_id = await new_order(amount=Decimal("10.10"))  # 5 % = 0.505
    o = (await pay(client, order_id, {"cardId": card, "promoId": await promo_id("-5% on delivery", "DXL")})).json()
    assert o["discount"] == 0.51


async def test_promo_once_per_user(client, clock):
    order_id, card = await setup(client, clock)
    promo = await promo_id()
    assert (await pay(client, order_id, {"cardId": card, "promoId": promo})).status_code == 200
    other = await new_order(shop="American Eagle")  # the promo's shop
    r = await pay(client, other, {"cardId": card, "promoId": promo})
    assert r.status_code == 409 and r.json() == {"message": "Promo already used", "field": "promoId", "code": None}
    assert (await row(other)).paid_at is None and await redemptions() == 1


async def test_promo_of_another_shop_is_refused(client, clock):
    """#242: a promo is for its own shop's orders; nothing is held, redeemed or paid."""
    order_id, card = await setup(client, clock)  # an American Eagle order
    r = await pay(client, order_id, {"cardId": card, "promoId": await promo_id(shop="Samsung Service Center")})
    assert r.status_code == 422, r.text
    assert r.json() == {"message": "This promo is for another shop", "field": "promoId", "code": None}
    db = await row(order_id)
    assert (db.payment_status, db.paid_at, db.discount, db.promo_id, db.drone_id) == ("unpaid", None, 0, None, None)
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Payment).where(Payment.order_id == db.id)) == 0
    assert await redemptions() == 0
    # the shop's own promo still works, and the refused one is still free for its own shop
    assert (await pay(client, order_id, {"cardId": card, "promoId": await promo_id()})).json()["discount"] == 4.40


async def test_promo_not_found_or_out_of_date(client, clock):
    order_id, card = await setup(client, clock)
    today = NOW.date()
    async with session_factory() as s:
        shop = await s.scalar(select(Shop).where(Shop.name == "DXL"))
        old = Promo(shop_id=shop.id, title="old", discount_percent=50, valid_from=today - timedelta(days=9),
                    valid_to=today - timedelta(days=1), logo="")
        soon = Promo(shop_id=shop.id, title="soon", discount_percent=50, valid_from=today + timedelta(days=1),
                     valid_to=today + timedelta(days=9), logo="")
        s.add_all([old, soon])
        await s.commit()
    for p in (str(old.id), str(soon.id), NO_ID, "nope", ""):
        r = await pay(client, order_id, {"cardId": card, "promoId": p})
        assert r.status_code == 422 and r.json() == {"message": "Promo not found", "field": "promoId", "code": None}, p
    assert (await row(order_id)).paid_at is None


async def test_promo_valid_on_its_last_day(client, clock):
    order_id, card = await setup(client, clock)
    promo = await promo_id()
    async with session_factory() as s:
        (await s.get(Promo, uuid.UUID(promo))).valid_to = NOW.date()
        await s.commit()
    clock.set(NOW.replace(hour=23, minute=59))
    assert (await pay(client, order_id, {"cardId": card, "promoId": promo})).status_code == 200


async def test_card_must_be_own(client, clock):
    clock.set(NOW)
    await register(client, "stranger@gmail.com")
    foreign = (await post(client, "/api/cards", CARD)).json()["id"]
    order_id, _ = await setup(client, clock)
    for c in (foreign, NO_ID, "nope", ""):
        r = await pay(client, order_id, {"cardId": c})
        assert r.status_code == 422 and r.json() == {"message": "Choose a card", "field": "cardId", "code": None}, c
    assert (await pay(client, order_id, {})).json()["field"] == "cardId"
    assert (await row(order_id)).paid_at is None


async def test_card_details_are_refused(client, clock, caplog):
    order_id, card = await setup(client, clock)
    caplog.set_level(logging.DEBUG)  # nothing of the pay body reaches any log, at any level
    for extra in ({"cvv": "123"}, {"CVC": "123"}, {"number": "4242424242424242"}, {"cardNumber": "4242424242424242"}):
        r = await pay(client, order_id, {"cardId": card, **extra})
        assert r.status_code == 422 and "4242" not in r.text and "123" not in r.text, extra
    assert (await row(order_id)).paid_at is None
    assert (await pay(client, order_id, {"cardId": card, "promoId": await promo_id()})).status_code == 200
    assert "/pay" in caplog.text  # logging is on: httpx logged the request line
    assert not any(s in caplog.text for s in ("4242424242424242", "cvv", "CVC", card)), caplog.text


async def test_bad_strings_are_422_not_500(client, clock):
    order_id, card = await setup(client, clock)
    for bad in ("\x00", "\ud800", "a\x07", "x" * 5000):
        for body in ({"cardId": bad}, {"cardId": card, "promoId": bad}):
            r = await pay(client, order_id, body)
            assert r.status_code == 422, (body, r.text)
    for body in ({"cardId": 5}, {"cardId": card, "promoId": 5}, {"cardId": None}):
        assert (await pay(client, order_id, body)).status_code == 422, body
    for field, body in (("cardId", {"cardId": "\x00" * 101}), ("promoId", {"cardId": card, "promoId": "x" * 101})):
        r = await pay(client, order_id, body)  # length is checked before the content
        assert r.json() == {"message": "String should have at most 100 characters", "field": field, "code": None}


async def test_foreign_or_missing_order_is_404(client, clock):
    order_id, _ = await setup(client, clock)
    await register(client, "stranger@gmail.com")
    card = (await post(client, "/api/cards", CARD)).json()["id"]
    for oid in (order_id, NO_ID, "nope"):
        r = await pay(client, oid, {"cardId": card})
        assert r.status_code == 404 and r.json() == {"message": "Order not found", "field": None, "code": None}, oid
    assert (await row(order_id)).paid_at is None


async def test_two_concurrent_payments_one_wins(client, clock):
    order_id, card = await setup(client, clock)
    body = {"cardId": card, "promoId": await promo_id()}
    rs = await asyncio.gather(pay(client, order_id, body), pay(client, order_id, body))
    assert sorted(r.status_code for r in rs) == [200, 409]
    assert await redemptions() == 1 and (await row(order_id)).discount == Decimal("4.40")


async def test_one_promo_on_two_orders_concurrently(client, clock):
    a, card = await setup(client, clock)
    b = await new_order(shop="American Eagle")
    promo = await promo_id()
    rs = await asyncio.gather(pay(client, a, {"cardId": card, "promoId": promo}),
                              pay(client, b, {"cardId": card, "promoId": promo}))
    assert sorted(r.status_code for r in rs) == [200, 409]
    loser = [r for r in rs if r.status_code == 409][0]
    assert loser.json() == {"message": "Promo already used", "field": "promoId", "code": None}
    assert await redemptions() == 1
    assert sorted([(await row(a)).paid_at is None, (await row(b)).paid_at is None]) == [False, True]


async def test_two_concurrent_payments_without_promo_one_wins(client, clock):
    order_id, card = await setup(client, clock)
    rs = await asyncio.gather(*(pay(client, order_id, {"cardId": card}) for _ in range(3)))
    assert sorted(r.status_code for r in rs) == [200, 409, 409]


async def test_pay_with_old_version_is_order_changed(client, clock):
    from test_orders import BATTERY, patch_address
    order_id, card = await setup(client, clock)
    assert (await patch_address(client, order_id, BATTERY, 1)).status_code == 200
    r = await pay(client, order_id, {"cardId": card, "promoId": await promo_id(), "version": 1})
    assert r.status_code == 409 and r.json() == {
        "message": "The order has changed. Check the new price.", "field": None, "code": "order_changed"}
    db = await row(order_id)
    assert (db.payment_status, db.paid_at, db.discount) == ("unpaid", None, 0) and await redemptions() == 0
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Payment).where(Payment.order_id == db.id)) == 0
    r = await pay(client, order_id, {"cardId": card, "version": 2})
    assert r.status_code == 200 and r.json()["version"] == 2


# The demo-card limit (#241): as the mono invoice limit, per user and per IP.

async def test_card_rate_limit_per_user(client, clock):
    first, card = await setup(client, clock)
    orders = [first] + [await new_order() for _ in range(11)]
    for o in orders[:10]:
        assert (await pay(client, o, {"cardId": card})).status_code == 200
    r = await pay(client, orders[10], {"cardId": card})
    assert r.status_code == 429 and r.headers["retry-after"] == "3600"
    assert r.json() == {"message": "Too many attempts. Try again in 60 minutes.", "field": None, "code": "demo_card"}
    assert (await row(orders[10])).payment_status == "unpaid"
    clock.advance(3600)  # the window is over
    assert (await pay(client, orders[10], {"cardId": card})).status_code == 200


async def test_card_rate_limit_per_ip(client, clock, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_ip_factor", 1)  # whatever the environment says
    await setup(client, clock)  # the seed: shops
    for i in range(4):  # 3 users × 10 payments fill the IP's 30; no user is over their own 10
        email = f"u{i}@x.io"
        await register(client, email)
        card = (await add(client))["id"]
        for n in range(10 if i < 3 else 1):
            r = await pay(client, await new_order(email=email), {"cardId": card})
            assert r.status_code == (200 if i < 3 else 429), (i, n, r.text)
    assert r.json()["code"] == "demo_card_ip" and "retry-after" in r.headers


async def test_refused_card_payments_count(client, clock):
    """As on the mono path: the attempt is counted before the order is checked."""
    order_id, card = await setup(client, clock)
    assert (await pay(client, order_id, {"cardId": card})).status_code == 200
    other = await new_order()
    assert (await pay(client, order_id, {"cardId": card})).status_code == 409  # already paid
    assert (await pay(client, other, {"cardId": card, "version": 7})).status_code == 409  # order_changed
    assert (await pay(client, other, {})).status_code == 422  # no card
    for _ in range(6):
        assert (await pay(client, order_id, {"cardId": card})).status_code == 409
    assert (await pay(client, other, {"cardId": card})).status_code == 429
