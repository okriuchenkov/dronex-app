"""Promos and the demo payment. No payment provider: the order is marked paid, card data never reaches the server."""
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import clock
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.models import Card, Order, Promo, PromoRedemption, Shop
from app.routers.orders import OrderOut, out, parse_id
from app.schemas import Api, Text

router = APIRouter(prefix="/api", tags=["promos"])

Id = Annotated[Text, Field(max_length=100)]
CARD_DATA = {"cvv", "cvc", "number", "cardnumber", "pan", "securitycode"}


class PromoOut(Api):
    id: str
    shop: str
    title: str
    discount_percent: int
    valid_from: date
    valid_to: date
    logo: str
    used: bool


class PayIn(Api):  # amount, discount, status, paidAt and the like are ignored: pydantic drops extras
    card_id: Id
    promo_id: Id | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_card_data(cls, data):
        # The CVV is checked in the browser only; a client that sends it (or the number) gets a 422, never a payment.
        if isinstance(data, dict) and any(re.sub("[^a-z]", "", str(k).lower()) in CARD_DATA for k in data):
            raise ValueError("Card details must not be sent")
        return data


@router.get("/promos")
async def promos(user: CurrentUser, db: SessionDep) -> list[PromoOut]:
    today = clock.now().date()
    used = Promo.id.in_(select(PromoRedemption.promo_id).where(PromoRedemption.user_id == user.id))
    rows = await db.execute(select(Promo, Shop.name, used).join(Shop)
                            .where(Promo.valid_from <= today, Promo.valid_to >= today).order_by(Shop.name, Promo.title))
    return [PromoOut(id=str(p.id), shop=shop, title=p.title, discount_percent=p.discount_percent,
                     valid_from=p.valid_from, valid_to=p.valid_to, logo=p.logo, used=u) for p, shop, u in rows]


@router.post("/orders/{order_id}/pay")
async def pay(order_id: str, body: PayIn, user: CurrentUser, db: SessionDep) -> OrderOut:
    oid = parse_id(order_id)
    # Row lock: a second payment of the same order waits here and then sees paid_at.
    order = oid and await db.scalar(
        select(Order).where(Order.id == oid, Order.user_id == user.id).with_for_update())
    if not order:
        raise ApiError(404, "Order not found")
    if order.paid_at:
        raise ApiError(409, "This order has already been paid")
    card_id = parse_id(body.card_id)
    if not card_id or not await db.scalar(select(Card.id).where(Card.id == card_id, Card.user_id == user.id)):
        raise ApiError(422, "Choose a card", "cardId")
    now = clock.now()
    if body.promo_id is not None:
        pid, today = parse_id(body.promo_id), now.date()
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
    order.paid_at = now
    try:
        await db.commit()
    except IntegrityError:  # the same promo redeemed by a parallel payment of another order: the PK says no
        await db.rollback()
        raise ApiError(409, "Promo already used", "promoId") from None
    return out(order, await db.get(Shop, order.shop_id))
