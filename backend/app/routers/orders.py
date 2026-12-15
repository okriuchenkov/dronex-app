import math
import random
import string
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AfterValidator, Field
from sqlalchemy import select

from app import clock, orders
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.geo import build_route, distance_km, flight_seconds, in_service_area, price
from app.models import Order, Shop
from app.schemas import Api, Text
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
    return OrderOut(
        id=str(o.id), tracking_number=o.tracking_number, shop=shop.name, shop_id=str(shop.id),
        category=shop.category, status=orders.status(o, clock.now()), created_at=o.created_at, paid_at=o.paid_at,
        eta=orders.eta(o), address=o.address, amount=o.amount, taxes=o.taxes, discount=o.discount)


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


class TrackingOut(Api):
    order_id: str
    route: list[list[float]]
    paid_at: datetime
    duration_s: int
    stage: str
    stages: list[dict]
    eta: datetime


@router.get("/{order_id}/tracking")
async def tracking(order_id: str, user: CurrentUser, db: SessionDep) -> TrackingOut:
    oid = parse_id(order_id)
    o = oid and (await db.scalars(select(Order).where(Order.id == oid, Order.user_id == user.id))).first()
    if not o:
        raise ApiError(404, "Order not found")
    if o.paid_at is None:
        raise ApiError(409, "Order is not paid yet")
    done = orders.stages(o, clock.now())
    return TrackingOut(order_id=str(o.id), route=o.route, paid_at=o.paid_at, duration_s=o.duration_s,
                       stage=done[-1]["stage"], stages=done, eta=orders.eta(o))
