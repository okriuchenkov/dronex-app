"""What can be done to an order, outside any router: the order routes and the M6 agent call the same code."""
import uuid
from typing import Annotated

from pydantic import AfterValidator, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError
from app.geo import build_route, distance_km, flight_seconds, in_service_area, price
from app.models import Order, Shop
from app.schemas import Api, Text
from app.settings import settings

ORDER_CHANGED = "The order has changed. Check the new price."


def _label(v: str) -> str:
    if not v.strip():
        raise ValueError("Enter an address")
    return v


class AddressIn(Api):
    label: Annotated[Text, Field(min_length=1, max_length=200), AfterValidator(_label)]
    lng: Annotated[float, Field(allow_inf_nan=False)]
    lat: Annotated[float, Field(allow_inf_nan=False)]


def parse_id(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


async def plan(db: AsyncSession, shop_id: str, a: AddressIn):
    """Shared by quote, create and change_address, so all give the same answer: (shop, amount, taxes, duration_s, route)."""
    sid = parse_id(shop_id)
    shop = sid and await db.get(Shop, sid)
    if not shop:
        raise ApiError(422, "Choose a shop", "shopId")
    if not in_service_area(a.lng, a.lat):
        raise ApiError(422, "We don't deliver there yet", "address")
    dest = (a.lng, a.lat)
    km = distance_km((shop.lng, shop.lat), dest)
    amount, taxes = price(km)
    return shop, amount, taxes, flight_seconds(km, settings.flight_scale), build_route((shop.lng, shop.lat), dest)


async def own(db: AsyncSession, order_id: str, user, lock: bool = False) -> Order:
    """The user's order, or 404. lock: the order's row lock (till commit), fresh from the database; every change of
    an order and its transactions (pay, cancel, change_address, payments.apply_mono) takes it first."""
    oid = parse_id(order_id)
    q = select(Order).where(Order.id == oid, Order.user_id == user.id)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    order = oid and await db.scalar(q)
    if not order:
        raise ApiError(404, "Order not found")
    return order


def same_version(order: Order, version: int | None) -> None:
    """The client saw another version of the order (a change in another tab): it must look again before acting."""
    if version is not None and version != order.version:
        raise ApiError(409, ORDER_CHANGED, code="order_changed")


async def change_address(db: AsyncSession, user, order_id: str, address: AddressIn, version: int) -> Order:
    """Move an unpaid order to another address: the server prices it anew (no discount before payment, no flight plan
    yet). The current address changes nothing, whatever the version; a real change raises the version. Commits."""
    order = await own(db, order_id, user, lock=True)
    if order.payment_status == "pending":
        raise ApiError(409, "This order is being paid")
    if order.payment_status != "unpaid":
        raise ApiError(409, "Only an unpaid order can change its address")
    if (order.address, order.lng, order.lat) == (address.label, address.lng, address.lat):
        return order  # before the version: a double-submitted Save gets the current order (and version), not a 409
    same_version(order, version)
    _shop, order.amount, order.taxes, order.duration_s, order.route = await plan(db, str(order.shop_id), address)
    order.address, order.lng, order.lat, order.version = address.label, address.lng, address.lat, order.version + 1
    await db.commit()
    return order
