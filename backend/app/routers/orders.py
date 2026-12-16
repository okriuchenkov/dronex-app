import math
import random
import re
import string
import uuid
from dataclasses import asdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AfterValidator, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import clock, flight, orders, payments
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.geo import build_route, distance_km, flight_seconds, in_service_area, price
from app.models import Card, Order, Payment, Promo, PromoRedemption, Shop
from app.schemas import Api, Id, Text
from app.settings import settings

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _label(v: str) -> str:
    if not v.strip():
        raise ValueError("Enter an address")
    return v


class AddressIn(Api):
    label: Annotated[Text, Field(min_length=1, max_length=200), AfterValidator(_label)]
    lng: Annotated[float, Field(allow_inf_nan=False)]
    lat: Annotated[float, Field(allow_inf_nan=False)]


class OrderIn(Api):  # amount, status, paidAt, durationS, route and the like are ignored: pydantic drops extras
    shop_id: str
    address: AddressIn


class QuoteOut(Api):
    amount: float
    taxes: float
    total: float
    eta_minutes: int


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
    address: str
    amount: float
    taxes: float
    discount: float


def out(o: Order, shop: Shop) -> OrderOut:
    now = clock.now()
    return OrderOut(
        id=str(o.id), tracking_number=o.tracking_number, shop=shop.name, shop_id=str(shop.id),
        category=shop.category, status=orders.status(o, now), created_at=o.created_at, paid_at=o.paid_at,
        eta=orders.eta(o, now), address=o.address, amount=o.amount, taxes=o.taxes, discount=o.discount)


def parse_id(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


async def plan(db: SessionDep, body: OrderIn):
    """Shared by quote and create, so both give the same answer: (shop, amount, taxes, duration_s, route)."""
    shop_id = parse_id(body.shop_id)
    shop = shop_id and await db.get(Shop, shop_id)
    if not shop:
        raise ApiError(422, "Choose a shop", "shopId")
    a = body.address
    if not in_service_area(a.lng, a.lat):
        raise ApiError(422, "We don't deliver there yet", "address")
    dest = (a.lng, a.lat)
    km = distance_km((shop.lng, shop.lat), dest)
    amount, taxes = price(km)
    return shop, amount, taxes, flight_seconds(km, settings.flight_scale), build_route((shop.lng, shop.lat), dest)


@router.post("/quote")
async def quote(body: OrderIn, _: CurrentUser, db: SessionDep) -> QuoteOut:
    _shop, amount, taxes, duration, _route = await plan(db, body)
    return QuoteOut(amount=amount, taxes=taxes, total=amount + taxes, eta_minutes=max(1, math.ceil(duration / 60)))


@router.post("", status_code=201)
async def create(body: OrderIn, user: CurrentUser, db: SessionDep) -> OrderOut:
    shop, amount, taxes, duration, route = await plan(db, body)
    for _ in range(5):  # ~6e11 numbers: a collision is practically impossible, the unique index is the backstop
        track = "DX" + "".join(random.choices(string.digits, k=9)) + "".join(random.choices(string.ascii_uppercase, k=2))
        if not await db.scalar(select(Order.id).where(Order.tracking_number == track)):
            break
    else:
        raise ApiError(503, "Try again")
    order = Order(user_id=user.id, shop_id=shop.id, tracking_number=track, address=body.address.label,
                  lng=body.address.lng, lat=body.address.lat, amount=amount, taxes=taxes, discount=0,
                  route=route, duration_s=duration)
    db.add(order)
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
    status: orders.Status


@router.get("/{order_id}/tracking")
async def tracking(order_id: str, user: CurrentUser, db: SessionDep) -> TrackingOut:
    oid = parse_id(order_id)
    o = oid and (await db.scalars(select(Order).where(Order.id == oid, Order.user_id == user.id))).first()
    if not o:
        raise ApiError(404, "Order not found")
    if o.payment_status != "paid":
        raise ApiError(409, "Order is not paid yet")
    now = clock.now()
    return TrackingOut(order_id=str(o.id), route=o.route, departs_at=o.departs_at, status=orders.status(o, now),
                       **asdict(flight.state(o, now)))


CARD_DATA = {"cvv", "cvc", "number", "cardnumber", "pan", "securitycode"}


class PayIn(Api):  # amount, discount, status, paidAt and the like are ignored: pydantic drops extras
    method: Literal["card", "mono"] = "card"  # card: the demo payment with a saved card (no provider, no charge)
    card_id: Id | None = None
    promo_id: Id | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_card_data(cls, data):
        # The CVV is checked in the browser only; a client that sends it (or the number) gets a 422, never a payment.
        if isinstance(data, dict) and any(re.sub("[^a-z]", "", str(k).lower()) in CARD_DATA for k in data):
            raise ValueError("Card details must not be sent")
        return data


@router.post("/{order_id}/pay")
async def pay(order_id: str, body: PayIn, user: CurrentUser, db: SessionDep) -> OrderOut:
    """Demo payment: no payment provider, the order is just marked paid; card data never reaches the server."""
    if body.method == "mono":
        raise ApiError(501, "This payment method is not available yet")
    oid = parse_id(order_id)
    # Row lock: a second payment of the same order waits here and then sees it paid.
    order = oid and await db.scalar(
        select(Order).where(Order.id == oid, Order.user_id == user.id).with_for_update())
    if not order:
        raise ApiError(404, "Order not found")
    if order.payment_status != "unpaid":
        raise ApiError(409, "This order has already been paid")
    card_id = body.card_id and parse_id(body.card_id)
    card = card_id and await db.scalar(select(Card).where(Card.id == card_id, Card.user_id == user.id))
    if not card:
        raise ApiError(422, "Choose a card", "cardId")
    if body.promo_id is not None:
        pid, today = parse_id(body.promo_id), clock.today()
        promo = pid and await db.scalar(
            select(Promo).where(Promo.id == pid, Promo.valid_from <= today, Promo.valid_to >= today))
        if not promo:
            raise ApiError(422, "Promo not found", "promoId")
        if await db.get(PromoRedemption, (promo.id, user.id)):
            raise ApiError(409, "Promo already used", "promoId")
        # Discount on the delivery amount only, never on taxes.
        order.discount = (order.amount * promo.discount_percent / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        order.promo_id = promo.id
        db.add(PromoRedemption(promo_id=promo.id, user_id=user.id, order_id=order.id))
    now = clock.now()
    flight.start(order, now)
    db.add(Payment(order_id=order.id, user_id=user.id, provider="demo_card", kind="payment", status="success",
                   amount_usd=payments.total_usd(order), card_last4=card.last4, created_at=now))
    try:
        await db.commit()
    except IntegrityError:  # the same promo redeemed by a parallel payment of another order: the PK says no
        await db.rollback()
        raise ApiError(409, "Promo already used", "promoId") from None
    return out(order, await db.get(Shop, order.shop_id))


@router.post("/{order_id}/cancel")
async def cancel(order_id: str, user: CurrentUser, db: SessionDep) -> OrderOut:
    """Cancel with a full refund while the drone is still at the shop (now < departs_at). The promo is not given back."""
    oid = parse_id(order_id)
    order = oid and await db.scalar(
        select(Order).where(Order.id == oid, Order.user_id == user.id).with_for_update())
    if not order:
        raise ApiError(404, "Order not found")
    if order.payment_status != "paid":
        raise ApiError(409, "This order is not paid")
    now = clock.now()  # read after the row lock: the edge is decided at the moment the cancel actually happens
    if now >= order.departs_at:
        raise ApiError(409, "The drone has already left")
    paid = await db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.kind == "payment",
                                                 Payment.status == "success"))
    # demo_card / demo_seed: no provider, the refund is instant
    db.add(Payment(order_id=order.id, user_id=user.id, provider=paid.provider, kind="refund", status="success",
                   amount_usd=paid.amount_usd, card_last4=paid.card_last4, created_at=now))
    order.payment_status = "cancelled"
    await db.commit()
    return out(order, await db.get(Shop, order.shop_id))
