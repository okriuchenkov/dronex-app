"""What can be done to an order, outside any router: the order routes and the M6 agent call the same code."""
import asyncio
import logging
import random
import string
import uuid
from typing import Annotated

from pydantic import AfterValidator, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cart, clock, mono, stock
from app.cart import CartOut
from app.errors import ApiError
from app.geo import build_route, distance_km, flight_seconds, in_service_area, price
from app.models import CartItem, Order, OrderItem, Payment, Shop
from app.schemas import Api, Text
from app.settings import settings

log = logging.getLogger(__name__)
ORDER_CHANGED = "The order has changed. Check the new price."
LAPSED = "The payment page expired. Check the order and press Pay again."  # same code, no price changed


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


async def tracking_number(db: AsyncSession) -> str:
    for _ in range(5):  # ~6e11 numbers: a collision is practically impossible, the unique index is the backstop
        track = "DX" + "".join(random.choices(string.digits, k=9)) + "".join(random.choices(string.ascii_uppercase, k=2))
        if not await db.scalar(select(Order.id).where(Order.tracking_number == track)):
            return track
    raise ApiError(503, "Try again")


async def replay(db: AsyncSession, user, key: uuid.UUID | None, a: AddressIn) -> Order | None:
    """The order this user already made with this Idempotency-Key, None if there is none; another address: 409.
    The cart is not compared: a replay comes after its checkout emptied it."""
    o = key and await db.scalar(select(Order).where(Order.user_id == user.id, Order.idempotency_key == key))
    if not o:
        return None
    if (o.lng, o.lat) != (a.lng, a.lat):
        raise ApiError(409, "This order was already created with other details")
    return o


async def cart_to_buy(db: AsyncSession, user) -> CartOut:
    """The user's cart for a quote or a checkout; an empty one is 422 cart_empty."""
    c = await cart.get(db, user)
    if not c.lines:
        raise ApiError(422, "Your cart is empty", code="cart_empty")
    return c


async def checkout(db: AsyncSession, user, a: AddressIn, key: uuid.UUID | None) -> Order:
    """Take every line of the cart or nothing (M6b). Locks: the user's row (cart.lock), then the cart's shelf rows in
    id order; the clock is read and the stock counted only after them, so the last pack goes to one buyer. A refusal
    is 409 out_of_stock with the lines that do not fit and writes nothing; the cart stays. Commits."""
    await cart.lock(db, user)
    if again := await replay(db, user, key, a):
        return again
    c = await cart_to_buy(db, user)
    shop, amount, taxes, duration, route = await plan(db, c.shop.id, a)
    track = await tracking_number(db)
    ids = [uuid.UUID(ln.stock_id) for ln in c.lines]
    shelves = {r.id: r for r in await stock.lock(db, ids)}  # fresh prices too
    now = clock.now()
    left = await stock.available(db, ids, now)
    short = [{"stockId": ln.stock_id, "product": ln.product, "variant": ln.variant, "requested": ln.quantity,
              "available": left[i]} for i, ln in zip(ids, c.lines) if ln.quantity > left[i]]
    if short:
        await db.rollback()  # the locks go now, not when the session closes
        raise out_of_stock(short)
    items = [OrderItem(stock_id=i, quantity=ln.quantity, product=ln.product, variant=ln.variant,
                       unit_price=shelves[i].price) for i, ln in zip(ids, c.lines)]
    order = Order(user_id=user.id, shop_id=shop.id, tracking_number=track, address=a.label, lng=a.lng, lat=a.lat,
                  amount=amount, taxes=taxes, discount=0, route=route, duration_s=duration, idempotency_key=key,
                  goods_total=sum(it.unit_price * it.quantity for it in items), held_until=now + stock.HOLD,
                  created_at=now, items=items)
    db.add(order)
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    await db.refresh(order, ["items"])  # the lines' photos are read from the database, not set
    return order


def out_of_stock(lines: list[dict]) -> ApiError:
    return ApiError(409, "Some items are no longer available", code="out_of_stock", extra={"lines": lines})


async def rearm(db: AsyncSession, user, order_id: str) -> bool:
    """The first step of every payment, in a short transaction of its own (commits): an unpaid order with lines holds
    its goods for another HOLD. Locks: the order, then its shelf rows; the clock is read after them. A hold that is
    over counts the stock again: not enough is 409 out_of_stock and the order stays unpaid. Anything else (paid,
    pending, no lines) changes nothing and lets the payment answer as today. True when the hold was armed: the
    payment checks it under its own lock (`not_rearmed`)."""
    order = await own(db, order_id, user, lock=True)
    ids = [it.stock_id for it in order.items]
    if order.payment_status != "unpaid" or not ids:
        await db.commit()  # the order's lock goes now (a rollback would expire `user` for the payment after it)
        return False
    await stock.lock(db, ids)
    now = clock.now()
    if order.held_until <= now:
        left = await stock.available(db, ids, now, exclude_order=order.id)
        short = [{"stockId": str(it.stock_id), "product": it.product, "variant": it.variant, "requested": it.quantity,
                  "available": left[it.stock_id]} for it in order.items if it.quantity > left[it.stock_id]]
        if short:
            await db.rollback()
            raise out_of_stock(short)
    order.held_until = now + stock.HOLD
    await db.commit()
    return True


def not_rearmed(order: Order, rearmed: bool) -> None:
    """Under the payment's own order lock: an unpaid order of goods this payment did not re-arm went pending → unpaid
    (failed or expired invoice) after the re-arm looked, and its goods may be someone else's now. Pressing Pay again
    re-arms it."""
    if order.payment_status == "unpaid" and order.items and not rearmed:
        raise ApiError(409, LAPSED, code="order_changed")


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
    if order.payment_status in ("cancelled", "cancelling"):  # a second press: refunded, or being refunded
        raise ApiError(409, "This order was already cancelled")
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


async def cancel_unpaid(db: AsyncSession, user, order_id: str) -> Order:
    """Drop an order that was never paid (M6b): no payment row, no refund, and its goods are free at once; giving
    back takes no shelf lock. A second press gives the order as it is. The agent's card calls it too (#337). Commits."""
    order = await own(db, order_id, user, lock=True)
    if order.payment_status == "pending":
        raise ApiError(409, "This order is being paid")
    if order.payment_status == "unpaid":
        order.payment_status = "cancelled"
    elif order.payment_status != "cancelled" or order.paid_at is not None:
        raise ApiError(409, "This order has already been paid")  # paid since the router looked
    await db.commit()
    return order


async def back_to_cart(db: AsyncSession, user, order_id: str) -> CartOut:
    """"Back to the cart" when the goods no longer fit at payment: the unpaid order is cancelled and the cart becomes
    its lines that are still available, each at most what is left (and 10); lines with nothing left go. The cart holds
    nothing, so no shelf lock. Locks: the user's row (cart.lock), then the order. Commits."""
    await cart.lock(db, user)
    order = await own(db, order_id, user, lock=True)
    if order.payment_status == "pending":
        raise ApiError(409, "This order is being paid")
    if order.payment_status != "unpaid" or not order.items:
        raise ApiError(409, "Only an unpaid order of goods can go back to the cart")
    order.payment_status = "cancelled"
    left = await stock.available(db, [it.stock_id for it in order.items], clock.now(), exclude_order=order.id)
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.add_all(CartItem(user_id=user.id, stock_id=it.stock_id, quantity=n) for it in order.items
               if (n := min(it.quantity, left[it.stock_id], cart.MAX_QUANTITY)) > 0)
    await db.commit()
    return await cart.get(db, user)
