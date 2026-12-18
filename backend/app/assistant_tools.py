"""The assistant's tools: read-only, every query filtered by the session's user (deps.user_id), which the model never
sees or picks. A foreign order is "not found", like a wrong number. Times come formatted in the request's zone, so the
model only copies strings. Docstrings are what the model reads."""
import math
from datetime import datetime, timedelta

from pydantic_ai import RunContext, Tool
from sqlalchemy import select

from app import clock, flight, orders, payments
from app.assistant import Deps, as_uuid
from app.models import Order, Payment, Promo, PromoRedemption, Shop

LIMIT = 20
NOT_FOUND = {"error": "Order not found"}


def _span(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "")
    return f"{minutes // 1440} days"


def _time(deps: Deps, t: datetime | None) -> dict | None:
    """{"time": "2:12 PM", "relative": "in 12 min"} in the request's zone; the date too when it is not today there."""
    if t is None:
        return None
    local, today = t.astimezone(deps.tz), deps.now.astimezone(deps.tz).date()
    clock_time = f"{local.hour % 12 or 12}:{local:%M %p}"
    seconds = (t - deps.now).total_seconds()
    minutes = round(abs(seconds) / 60)
    return {"time": clock_time if local.date() == today else f"{local:%b} {local.day}, {clock_time}",
            "relative": "now" if not minutes else f"in {_span(minutes)}" if seconds > 0 else f"{_span(minutes)} ago"}


async def own_order(deps: Deps, order: str) -> tuple[Order, Shop] | None:
    """The user's order by tracking number (any case) or id."""
    oid = as_uuid(order.strip())
    where = Order.id == oid if oid else Order.tracking_number == order.strip().upper()
    return (await deps.db.execute(select(Order, Shop).join(Shop).where(where, Order.user_id == deps.user_id))).first()


async def _find(ctx: RunContext[Deps], order: str) -> tuple[Order, Shop] | None:
    """The user's order by tracking number (any case) or id; seen in this turn when found."""
    row = await own_order(ctx.deps, order)
    if row:
        ctx.deps.seen_orders.add(row[0].id)
    return row


async def list_orders(ctx: RunContext[Deps], status: orders.Status | None = None) -> dict:
    """The user's orders, newest first, at most 20; only those in `status` when it is given
    ("in_progress" = the drone is flying or about to take off)."""
    d = ctx.deps
    rows = await d.db.execute(select(Order, Shop).join(Shop).where(Order.user_id == d.user_id)
                              .order_by(Order.created_at.desc(), Order.id))
    found = [(o, s) for o, s in rows if status is None or orders.status(o, d.now) == status][:LIMIT]
    d.seen_orders.update(o.id for o, _ in found)
    return {"orders": [{"id": str(o.id), "trackingNumber": o.tracking_number, "shop": s.name,
                        "status": orders.status(o, d.now), "eta": _time(d, orders.eta(o, d.now)),
                        "amount": float(payments.total_usd(o))} for o, s in found]}


async def get_order_tracking(ctx: RunContext[Deps], order: str) -> dict:
    """One order's flight: stage, progress, planned ETA (without delays), current ETA, the delays that have happened
    (kind "wind" = headwind, "hold" = the drone waited in place; each with the seconds it added), departure time and
    minutes left, and the drone's code (null for old orders). `eta` minus `plannedEta` is exactly the sum of `delays`:
    with no delays the parcel is on time.
    `order` is a tracking number or an order id."""
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    (o, s), d = row, ctx.deps
    out = {"id": str(o.id), "trackingNumber": o.tracking_number, "shop": s.name, "status": orders.status(o, d.now)}
    if o.payment_status != "paid":  # no flight: not paid yet, or cancelled
        return out
    st = flight.state(o, d.now)
    return out | {
        "stage": st.stage, "drone": o.drone and o.drone.code, "progressPercent": round(st.progress * 100),
        "departsAt": _time(d, o.departs_at),
        "plannedEta": _time(d, o.departs_at + timedelta(seconds=o.duration_s)), "eta": _time(d, st.eta),
        "minutesLeft": max(0, math.ceil((st.eta - d.now).total_seconds() / 60)),
        "delays": [{"kind": e["kind"], "at": _time(d, e["at"]), "addedSeconds": e["delayS"]} for e in st.events]}


async def get_order_payments(ctx: RunContext[Deps], order: str) -> dict:
    """The order's payments and refunds, oldest first: kind, provider, amount in USD, status, time.
    `order` is a tracking number or an order id."""
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    d = ctx.deps
    rows = await d.db.scalars(select(Payment).where(Payment.order_id == row[0].id, Payment.user_id == d.user_id)
                              .order_by(Payment.created_at, Payment.kind))
    return {"payments": [{"kind": p.kind, "provider": p.provider, "amount": float(p.amount_usd), "status": p.status,
                          "at": _time(d, p.created_at)} for p in rows]}


async def list_promos(ctx: RunContext[Deps]) -> dict:
    """The promos valid today: shop, title, discount on delivery in percent, and whether the user already used it."""
    today, uid = clock.today(), ctx.deps.user_id
    used = Promo.id.in_(select(PromoRedemption.promo_id).where(PromoRedemption.user_id == uid))
    rows = await ctx.deps.db.execute(select(Promo, Shop.name, used).join(Shop)
                                     .where(Promo.valid_from <= today, Promo.valid_to >= today)
                                     .order_by(Shop.name, Promo.title))
    return {"promos": [{"shop": shop, "title": p.title, "discountPercent": p.discount_percent, "used": u}
                       for p, shop, u in rows]}


async def cancellation_status(ctx: RunContext[Deps], order: str) -> dict:
    """Whether the order can be cancelled now. The rule: a paid order can be cancelled with a full refund until the
    drone takes off (30 s after payment, or later when it waits for a free drone). Gives the seconds left, or why not
    ("departed", "not_paid", "cancelled", "delivered"). The assistant never cancels: the user does it on the order screen.
    `order` is a tracking number or an order id."""
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    o, now = row[0], ctx.deps.now
    reason = {"unpaid": "not_paid", "pending": "not_paid", "cancelling": "cancelled",
              "cancelled": "cancelled"}.get(o.payment_status)
    if not reason and now >= o.departs_at:
        reason = "delivered" if orders.status(o, now) == "delivered" else "departed"
    left = None if reason else math.ceil((o.departs_at - now).total_seconds())
    return {"canCancel": not reason, "secondsLeft": left, "reason": reason}


# sequential: pydantic-ai runs the calls of one response concurrently, and they all share deps.db (one AsyncSession
# must never be used by several tasks). The queries take milliseconds.
TOOLS = [Tool(f, sequential=True)
         for f in (list_orders, get_order_tracking, get_order_payments, list_promos, cancellation_status)]
