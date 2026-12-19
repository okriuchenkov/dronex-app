import asyncio
import logging
import math
import re
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Request
from pydantic import model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import clock, fleet, flight, limits, mono, order_actions, orders, payments
from app.auth import CurrentUser
from app.cart import CartOut
from app.db import SessionDep
from app.errors import ApiError
from app.limits import Rule, client_ip
from app.models import Card, Order, Payment, Promo, PromoRedemption, Shop
from app.order_actions import AddressIn, change_address, own, parse_id, plan, same_version
from app.schemas import Api, Id
from app.settings import settings

router = APIRouter(prefix="/api/orders", tags=["orders"])
log = logging.getLogger(__name__)


class OrderIn(Api):  # amount, status, paidAt, durationS, route and the like are ignored: pydantic drops extras
    shop_id: str | None = None  # M6b: none = the cart's shop and goods; a shop = the delivery-only order (until Task 11)
    address: AddressIn


class QuoteOut(Api):
    goods: float = 0  # the cart's goods at today's prices; 0 for a delivery-only quote
    amount: float
    taxes: float
    total: float  # goods + amount + taxes
    eta_minutes: int
    takeoff_in_minutes: int  # an estimate (no lock): 0 = a drone is free, it leaves after the usual 30 s


class OrderLineOut(Api):  # a line of an order: the product, variant and price of its checkout
    stock_id: str
    product: str
    variant: str
    unit_price: float
    quantity: int
    image: str  # the product's photo


class OrderOut(Api):
    id: str
    tracking_number: str
    shop: str
    shop_id: str
    category: str
    status: orders.Status
    created_at: datetime
    paid_at: datetime | None = None
    eta: datetime | None = None
    drone: str | None = None  # the drone's code once paid; none for orders paid before the fleet
    departs_at: datetime | None = None  # takeoff time once paid
    address: str
    amount: float
    taxes: float
    discount: float
    version: int  # goes up when the content changes (the address): pay with the version the user saw
    eta_minutes: int  # flight time of the current address, rounded like QuoteOut.eta_minutes
    uah_per_usd: str  # the invoice's rate: the client shows ₴ = round half up (cents × rate), kopiyky as mono is asked
    goods: float = 0  # M6b: the lines' total at their checkout prices; 0 for a delivery-only order
    held_until: datetime | None = None  # M6b: an unpaid order holds its goods until then
    lines: list[OrderLineOut] = []


def out(o: Order, shop: Shop) -> OrderOut:
    now = clock.now()
    return OrderOut(
        id=str(o.id), tracking_number=o.tracking_number, shop=shop.name, shop_id=str(shop.id),
        category=shop.category, status=orders.status(o, now), created_at=o.created_at, paid_at=o.paid_at,
        eta=orders.eta(o, now), drone=o.drone and o.drone.code,
        departs_at=o.departs_at if o.payment_status == "paid" else None, address=o.address, amount=o.amount, taxes=o.taxes,
        discount=o.discount, version=o.version, eta_minutes=max(1, math.ceil(o.duration_s / 60)),
        uah_per_usd=str(payments.uah_rate()), goods=o.goods_total,
        held_until=o.held_until if o.payment_status == "unpaid" else None,
        lines=[OrderLineOut(stock_id=str(i.stock_id), product=i.product, variant=i.variant, unit_price=i.unit_price,
                       quantity=i.quantity, image=i.image) for i in o.items])


@router.post("/quote")
async def quote(body: OrderIn, user: CurrentUser, db: SessionDep) -> QuoteOut:
    """{address}: the cart's goods and its shop's delivery; takes nothing. {shopId, address}: delivery only."""
    shop_id, goods = body.shop_id, Decimal(0)
    if shop_id is None:
        c = await order_actions.cart_to_buy(db, user)
        shop_id, goods = c.shop.id, Decimal(str(c.goods_total))
    _shop, amount, taxes, duration, _route = await plan(db, shop_id, body.address)
    return QuoteOut(goods=goods, amount=amount, taxes=taxes, total=goods + amount + taxes,
                    eta_minutes=max(1, math.ceil(duration / 60)),
                    takeoff_in_minutes=await fleet.takeoff_in_minutes(db, user, duration, clock.now()))


async def replay(db: SessionDep, user, key: uuid.UUID, body: OrderIn) -> OrderOut | None:
    """The order this user already made with this key (the same details), None if there is none; other details: 409."""
    o = await order_actions.replay(db, user, key, body.address, body.shop_id)
    return o and out(o, await db.get(Shop, o.shop_id))


# Orders made per hour, both shapes; refused checkouts and replays count. Without it one account could keep the
# shared shelves held by checking out and never paying.
CHECKOUT = Rule("checkout", 20, timedelta(hours=1))
CHECKOUT_IP = Rule("checkout_ip", 60, timedelta(hours=1), per_ip=True)


@router.post("", status_code=201)
async def create(body: OrderIn, request: Request, user: CurrentUser, db: SessionDep,
                 idempotency_key: Annotated[uuid.UUID | None, Header()] = None) -> OrderOut:
    """{address}: the checkout of the cart (order_actions.checkout). {shopId, address}: a delivery-only order.
    Idempotency-Key (optional): the same key from the same user gives back the order it made, never a second one."""
    await limits.hit(db, [(CHECKOUT, str(user.id)), (CHECKOUT_IP, client_ip(request))])  # commits; before any lock
    if body.shop_id is None:
        order = await order_actions.checkout(db, user, body.address, idempotency_key)
        return out(order, await db.get(Shop, order.shop_id))
    if idempotency_key and (again := await replay(db, user, idempotency_key, body)):
        return again
    shop, amount, taxes, duration, route = await plan(db, body.shop_id, body.address)
    track = await order_actions.tracking_number(db)
    order = Order(user_id=user.id, shop_id=shop.id, tracking_number=track, address=body.address.label,
                  lng=body.address.lng, lat=body.address.lat, amount=amount, taxes=taxes, discount=0,
                  route=route, duration_s=duration, idempotency_key=idempotency_key, items=[])
    try:
        async with db.begin_nested():  # a savepoint: a full rollback() would expire `user` and break the session
            db.add(order)
    except IntegrityError:
        if not idempotency_key or not (again := await replay(db, user, idempotency_key, body)):
            raise
        return again  # a parallel request with the same key won the unique index
    await db.commit()
    return out(order, shop)


@router.get("")
async def list_orders(user: CurrentUser, db: SessionDep, status: orders.Status | None = Query(None)) -> list[OrderOut]:
    rows = await db.execute(select(Order, Shop).join(Shop).where(Order.user_id == user.id)
                            .order_by(Order.created_at.desc(), Order.id))
    now = clock.now()
    return [out(o, s) for o, s in rows if status is None or orders.status(o, now) == status]


@router.get("/{order_id}")
async def get_order(order_id: str, user: CurrentUser, db: SessionDep) -> OrderOut:
    oid = parse_id(order_id)
    row = oid and (await db.execute(select(Order, Shop).join(Shop).where(Order.id == oid, Order.user_id == user.id))).first()
    if not row:
        raise ApiError(404, "Order not found")
    return out(*row)


class StageOut(Api):
    stage: flight.Stage
    at: datetime


class EventOut(Api):
    at: datetime
    kind: Literal["wind", "hold"]
    delay_s: int


class TrackingOut(Api):
    order_id: str
    route: list[list[float]]
    position: tuple[float, float]
    progress: float
    stage: flight.Stage
    stages: list[StageOut]  # reached so far
    events: list[EventOut]  # happened so far: the ones still ahead stay secret
    eta: datetime
    departs_at: datetime
    drone: str | None
    status: orders.Status


@router.get("/{order_id}/tracking")
async def tracking(order_id: str, user: CurrentUser, db: SessionDep) -> TrackingOut:
    oid = parse_id(order_id)
    o = oid and (await db.scalars(select(Order).where(Order.id == oid, Order.user_id == user.id))).first()
    if not o:
        raise ApiError(404, "Order not found")
    if o.payment_status != "paid":
        raise ApiError(409, "Order is not paid yet")
    return track(o)


def track(o: Order) -> TrackingOut:
    now = clock.now()
    return TrackingOut(order_id=str(o.id), route=o.route, departs_at=o.departs_at, drone=o.drone and o.drone.code,
                       status=orders.status(o, now), **asdict(flight.state(o, now)))


@router.post("/{order_id}/breakdown")
async def breakdown(order_id: str, user: CurrentUser, db: SessionDep) -> TrackingOut:
    """Demo accounts only ("Simulate a breakdown"): the order's drone breaks down before takeoff and its waiting
    orders move (fleet.break_down). The answer is the order's tracking: its drone and takeoff time now."""
    if not user.is_demo:
        raise ApiError(403, "Only a demo account can simulate a breakdown", code="demo_only")
    order = await own(db, order_id, user)  # no lock: break_down takes the fleet's lock before any order's
    if order.payment_status != "paid" or not order.drone or order not in await fleet.break_down(db, order.drone):
        # not waiting on that drone once the locks were taken (a cancel came first, it took off): nothing changes
        await db.rollback()
        raise ApiError(409, "Only the drone of an order that has not taken off can break down")
    await db.commit()
    return track(order)  # fresh: break_down locked it with populate_existing


CARD_DATA = {"cvv", "cvc", "number", "cardnumber", "pan", "securitycode"}


class PayIn(Api):  # amount, discount, status, paidAt and the like are ignored: pydantic drops extras
    method: Literal["card", "mono"] = "card"  # card: the demo payment with a saved card (no provider, no charge)
    card_id: Id | None = None
    promo_id: Id | None = None
    version: int | None = None  # the order's version the user saw: another one = 409 order_changed, nothing charged

    @model_validator(mode="before")
    @classmethod
    def _no_card_data(cls, data):
        # The CVV is checked in the browser only; a client that sends it (or the number) gets a 422, never a payment.
        if isinstance(data, dict) and any(re.sub("[^a-z]", "", str(k).lower()) in CARD_DATA for k in data):
            raise ValueError("Card details must not be sent")
        return data


class PageOut(Api):
    page_url: str  # mono's payment page: the browser goes there


MONO_INVOICE = Rule("mono_invoice", 10, timedelta(hours=1))  # new invoices per user ("Try demo" must not flood mono)
MONO_INVOICE_IP = Rule("mono_invoice_ip", 30, timedelta(hours=1), per_ip=True)
DEMO_CARD = Rule("demo_card", 10, timedelta(hours=1))  # demo-card payments per user: each holds a slot of the shared fleet
DEMO_CARD_IP = Rule("demo_card_ip", 30, timedelta(hours=1), per_ip=True)


async def hold_promo(db: SessionDep, order: Order, user, promo_id: str | None) -> None:
    """Apply the promo to the order and take it from the user: for good on a card payment, for the invoice's life
    with mono (payments.apply_mono gives it back on failure)."""
    if promo_id is None:
        return
    pid, today = parse_id(promo_id), clock.today()
    promo = pid and await db.scalar(
        select(Promo).where(Promo.id == pid, Promo.valid_from <= today, Promo.valid_to >= today))
    if not promo:
        raise ApiError(422, "Promo not found", "promoId")
    if promo.shop_id != order.shop_id:  # a shop's promo is for that shop's orders only; the client is not trusted here
        raise ApiError(422, "This promo is for another shop", "promoId")
    if await db.get(PromoRedemption, (promo.id, user.id)):
        raise ApiError(409, "Promo already used", "promoId")
    # Discount on the delivery amount only, never on taxes.
    order.discount = (order.amount * promo.discount_percent / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    order.promo_id = promo.id
    db.add(PromoRedemption(promo_id=promo.id, user_id=user.id, order_id=order.id))


def not_payable(order: Order) -> None:
    if order.payment_status == "pending":
        raise ApiError(409, "This order is being paid")
    if order.payment_status in ("cancelled", "cancelling"):
        raise ApiError(409, "This order was cancelled")
    if order.payment_status != "unpaid":
        raise ApiError(409, "This order has already been paid")


async def commit_promo(db: SessionDep) -> None:
    try:
        await db.flush()
    except IntegrityError:  # the same promo redeemed by a parallel payment of another order: the PK says no
        await db.rollback()
        raise ApiError(409, "Promo already used", "promoId") from None


async def open_invoice(db: SessionDep, order: Order) -> Payment | None:
    """The order's mono invoice that is not closed (an order has at most one)."""
    return await db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.provider == "mono",
                                                 Payment.kind == "payment", Payment.status.not_in(payments.CLOSED)))


@router.post("/{order_id}/pay")
async def pay(order_id: str, body: PayIn, request: Request, user: CurrentUser, db: SessionDep) -> OrderOut | PageOut:
    """card: the demo payment, no provider, the order is paid at once (the answer is the order).
    mono: an invoice at plata by mono (the answer is its page); paid only when mono says so (payments.apply_mono).
    Card data never reaches the server."""
    if body.method == "mono":
        return await pay_mono(order_id, body, request, user, db)
    # Before the order's lock (hit commits); refused requests count too, as on the mono path.
    await limits.hit(db, [(DEMO_CARD, str(user.id)), (DEMO_CARD_IP, client_ip(request))])
    rearmed = await order_actions.rearm(db, user, order_id)  # commits: the shelf locks are gone before the fleet's
    # Row lock: a second payment of the same order waits here and then sees it paid.
    order = await own(db, order_id, user, lock=True)
    not_payable(order)
    order_actions.not_rearmed(order, rearmed)
    same_version(order, body.version)
    card_id = body.card_id and parse_id(body.card_id)
    card = card_id and await db.scalar(select(Card).where(Card.id == card_id, Card.user_id == user.id))
    if not card:
        raise ApiError(422, "Choose a card", "cardId")
    await hold_promo(db, order, user, body.promo_id)
    await commit_promo(db)
    now = clock.now()
    await fleet.launch(db, order, now)
    db.add(Payment(order_id=order.id, user_id=user.id, provider="demo_card", kind="payment", status="success",
                   amount_usd=payments.total_usd(order), card_last4=card.last4, created_at=now))
    await db.commit()
    return out(order, await db.get(Shop, order.shop_id))


async def pay_mono(order_id: str, body: PayIn, request: Request, user, db: SessionDep) -> PageOut:
    if not settings.mono_token:
        raise ApiError(503, "Payments are not available")
    rearmed = False
    if (await own(db, order_id, user)).payment_status != "pending":  # giving back a live invoice is not limited
        await limits.hit(db, [(MONO_INVOICE, str(user.id)), (MONO_INVOICE_IP, client_ip(request))])  # commits
        # Commits, so no shelf lock is held while mono is called below. A pending order holds while its invoice is open.
        rearmed = await order_actions.rearm(db, user, order_id)
    # Held while mono creates the invoice: a parallel Pay waits here, then gets the same page (Review Focus 5).
    order = await own(db, order_id, user, lock=True)
    if order.payment_status == "pending":
        # ponytail: the page is given back until reconcile() learns the invoice expired (≤ a minute after it did).
        return PageOut(page_url=(await open_invoice(db, order)).page_url)
    not_payable(order)
    order_actions.not_rearmed(order, rearmed)  # it was pending when looked at, and is not any more
    same_version(order, body.version)
    await hold_promo(db, order, user, body.promo_id)
    await commit_promo(db)
    total = payments.total_usd(order)
    kop, app_url = payments.uah_kop(total), settings.app_url.rstrip("/")
    try:
        invoice_id, page_url = await asyncio.to_thread(
            mono.create_invoice, kop, str(order.id), f"{app_url}/order/{order.id}/paid",
            f"{app_url}/api/payments/mono/webhook", payments.INVOICE_VALIDITY_S)
    except (mono.MonoError, KeyError, TypeError) as e:
        await db.rollback()  # the promo is not held, the order stays unpaid
        log.warning("mono invoice not created: %s", type(e).__name__)
        raise ApiError(502, "Could not start the payment, try again") from None
    order.payment_status = "pending"
    db.add(Payment(order_id=order.id, user_id=user.id, provider="mono", kind="payment", status="created",
                   amount_usd=total, amount_uah_kop=kop, invoice_id=invoice_id, page_url=page_url, created_at=clock.now()))
    await db.commit()
    return PageOut(page_url=page_url)


class AddressChangeIn(Api):
    address: AddressIn
    version: int  # the order's version the user saw


@router.patch("/{order_id}/address")
async def patch_address(order_id: str, body: AddressChangeIn, user: CurrentUser, db: SessionDep) -> OrderOut:
    """Only an unpaid order; the server prices it anew. A paid one is cancelled (full refund) and ordered again."""
    order = await change_address(db, user, order_id, body.address, body.version)
    return out(order, await db.get(Shop, order.shop_id))


@router.post("/{order_id}/payment/check")
async def payment_check(order_id: str, user: CurrentUser, db: SessionDep) -> OrderOut:
    """The return page from mono polls this: no webhook after CHECK_AFTER_S → ask mono (the webhook's path)."""
    order = await own(db, order_id, user)
    p = await open_invoice(db, order)
    if (order.payment_status == "pending" and p and settings.mono_token
            and clock.now() - p.updated_at >= timedelta(seconds=payments.CHECK_AFTER_S)):
        try:
            await payments.refresh(db, p.invoice_id)
        except mono.MonoError as e:
            log.warning("mono status check failed: %s", type(e).__name__)
    return out(order, await db.get(Shop, order.shop_id))


@router.post("/{order_id}/cancel")
async def cancel(order_id: str, user: CurrentUser, db: SessionDep) -> OrderOut:
    """Cancel with a full refund while the drone is still at the shop (now < departs_at). The promo is not given back.
    Demo card: refunded at once. mono: mono is asked to refund; "cancelling" till its answer (payments.apply_mono).
    An order never paid is dropped instead, with lines or without: no payment, no refund (order_actions.cancel_unpaid)."""
    o = await own(db, order_id, user)  # no lock: each action takes the order's own
    order = await (order_actions.cancel_unpaid if o.paid_at is None else order_actions.cancel)(db, user, order_id)
    return out(order, await db.get(Shop, order.shop_id))


@router.post("/{order_id}/back-to-cart")
async def back_to_cart(order_id: str, user: CurrentUser, db: SessionDep) -> CartOut:
    """The goods of an unpaid order no longer fit: cancel it and put its lines that are still available in the cart."""
    return await order_actions.back_to_cart(db, user, order_id)
