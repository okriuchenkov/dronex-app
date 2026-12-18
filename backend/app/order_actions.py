"""What can be done to an order, outside any router: the order routes and the M6 agent call the same code."""
import asyncio
import logging
import uuid
from typing import Annotated

from pydantic import AfterValidator, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, mono
from app.errors import ApiError
from app.geo import build_route, distance_km, flight_seconds, in_service_area, price
from app.models import Order, Payment, Shop
from app.schemas import Api, Text
from app.settings import settings

log = logging.getLogger(__name__)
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


async def cancel(db: AsyncSession, user, order_id: str) -> Order:
    """Cancel with a full refund while the drone is still at the shop (now < departs_at). The promo is not given back.
    Demo card: refunded at once. mono: mono is asked to refund; "cancelling" till its answer (payments.apply_mono).
    No version check: a breakdown moves a waiting order and raises its version, and the refund is the same. Locks the
    order and never the fleet (fleet.break_down). Commits."""
    order = await own(db, order_id, user, lock=True)
    if order.payment_status != "paid":
        raise ApiError(409, "This order is not paid")
    now = clock.now()  # read after the row lock: the edge is decided at the moment the cancel actually happens
    if now >= order.departs_at:
        raise ApiError(409, "The drone has already left")
    paid = await db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.kind == "payment",
                                                 Payment.status == "success"))
    if not paid:  # paid by M4.1 code just before transactions existed: nothing to refund from
        raise ApiError(409, "This order cannot be cancelled")
    refund = Payment(id=uuid.uuid4(), order_id=order.id, user_id=user.id, provider=paid.provider, kind="refund",
                     status="success", amount_usd=paid.amount_usd, amount_uah_kop=paid.amount_uah_kop,
                     card_last4=paid.card_last4, created_at=now)
    if paid.provider == "mono":
        try:  # the row lock is held meanwhile: a webhook about this order waits and then sees "cancelling"
            answer = await asyncio.to_thread(mono.cancel_invoice, paid.invoice_id, str(refund.id))
        except mono.MonoError as e:
            log.warning("mono cancel failed: %s", type(e).__name__)
            answer = {}
        if not isinstance(answer, dict) or answer.get("status") not in ("processing", "success"):
            raise ApiError(502, "Could not cancel, try again")
        refund.status, order.payment_status = "processing", "cancelling"
    else:  # demo_card / demo_seed: no provider, the refund is instant; the payment is refunded, like mono's
        paid.status, order.payment_status = "reversed", "cancelled"
    db.add(refund)
    await db.commit()
    return order
