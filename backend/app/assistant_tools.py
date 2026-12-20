"""The assistant's tools, every query filtered by the session's user (deps.user_id), which the model never sees or
picks. A foreign order is "not found", like a wrong number. Times come formatted in the request's zone, so the model
only copies strings. No tool writes anything: the three proposals leave (kind, payload, card) in deps, and the
router stores it as a pending action with the answer; only the user's button runs it (the cart too: find_products
only reads the user's own shelves). No result holds an address the user typed (those are on the card only).
Docstrings are what the model reads."""
import math
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import Field
from pydantic_ai import RunContext, Tool
from sqlalchemy import select

from app import cart, catalog, clock, fleet, flight, geo, order_actions, orders, payments, rules
from app.assistant import Deps, as_uuid
from app.db import session_factory
from app.errors import ApiError
from app.models import Order, Payment, Product, Promo, PromoRedemption, Shop, Stock, User, Variant

LIMIT = 20
NOT_FOUND = {"error": "Order not found among the user's orders. Do not look it up again: tell the user."}
PROVIDER_LABELS = {"mono": "card (plata by mono)", "demo_card": "card", "demo_seed": "card"}  # never the codes (#316)
SHOWN = "Shown to the user as a card, waiting for the button. Nothing has changed yet."
ONE_PROPOSAL = "Only one proposal per message: a card is already shown"
PAID_ADDRESS = ("A paid order cannot change its address. It can be cancelled before takeoff and ordered again to the "
                "new address.")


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
    """The order (its id and tracking number) and its payments and refunds, oldest first: kind, provider, amount in
    USD, status, time. `order` is a tracking number or an order id."""
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    d = ctx.deps
    rows = await d.db.scalars(select(Payment).where(Payment.order_id == row[0].id, Payment.user_id == d.user_id)
                              .order_by(Payment.created_at, Payment.kind))
    return {"id": str(row[0].id), "trackingNumber": row[0].tracking_number,
            "payments": [{"kind": p.kind, "provider": PROVIDER_LABELS.get(p.provider, "card"),
                          "amount": float(p.amount_usd), "status": p.status, "at": _time(d, p.created_at)}
                         for p in rows]}


async def list_promos(ctx: RunContext[Deps]) -> dict:
    """The promos valid today: shop, title, discount on delivery in percent, and whether the user already used it."""
    today, uid = clock.today(), ctx.deps.user_id
    used = Promo.id.in_(select(PromoRedemption.promo_id).where(PromoRedemption.user_id == uid))
    rows = await ctx.deps.db.execute(select(Promo, Shop.name, used).join(Shop)
                                     .where(Promo.valid_from <= today, Promo.valid_to >= today)
                                     .order_by(Shop.name, Promo.title))
    return {"promos": [{"shop": shop, "title": p.title, "discountPercent": p.discount_percent, "used": u}
                       for p, shop, u in rows]}


def _why_not(o: Order, now: datetime) -> str | None:
    """Why the order cannot be cancelled now, None when it can. A never-paid order can be dropped at any time (#337)."""
    if o.payment_status == "unpaid":
        return None
    reason = {"pending": "being_paid", "cancelling": "cancelled", "cancelled": "cancelled"}.get(o.payment_status)
    if not reason and now >= o.departs_at:
        reason = "delivered" if orders.status(o, now) == "delivered" else "departed"
    return reason


async def cancellation_status(ctx: RunContext[Deps], order: str) -> dict:
    """Whether the order can be cancelled now. The rule: a paid order can be cancelled with a full refund until the
    drone takes off (30 s after payment, or later when it waits for a free drone); an unpaid order can be cancelled at
    any time: it is dropped, nothing was charged, so there is no refund. Gives the seconds left (null for an unpaid
    order), or why not ("departed", "being_paid", "cancelled", "delivered"). To cancel, use propose_cancel: the user
    confirms it with the card's button.
    `order` is a tracking number or an order id."""
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    o, now = row[0], ctx.deps.now
    reason = _why_not(o, now)
    left = None if reason or not o.departs_at else math.ceil((o.departs_at - now).total_seconds())
    return {"canCancel": not reason, "secondsLeft": left, "reason": reason}


async def search_rules(ctx: RunContext[Deps], question: str) -> dict:
    """The Dronex delivery rules: the sections that answer the question, each with its heading, best first.
    Pass 1-3 key words, not the user's sentence (e.g. "refund", "cancel order", "change address", "sales tax"): the
    text search needs every word in one section. Call it once per question (twice at most), never many times in a row."""
    async with session_factory() as db:  # its own short session: the turn's is not held while Google embeds
        found = await rules.search(db, question)
    if not found:
        return {"answer": "The rules do not mention this."}
    ctx.deps.sources.update(c.heading for c in found)
    return {"sections": [{"heading": c.heading, "text": c.text} for c in found]}


async def find_address(ctx: RunContext[Deps], text: str) -> dict:
    """Delivery addresses whose label contains `text` (any case), at most 5. propose_address_change takes only one
    of these labels."""
    return {"addresses": [a["label"] for a in geo.suggest(text)]}


def _minutes(seconds: int) -> int:
    return max(1, math.ceil(seconds / 60))  # as the quote's etaMinutes


async def propose_address_change(ctx: RunContext[Deps], order: str, address: str) -> dict:
    """Propose a new delivery address for an unpaid order: the user sees a card with the new price and confirms it
    with its button; nothing changes before that. `address` is a label from find_address.
    `order` is a tracking number or an order id."""
    d = ctx.deps
    if d.proposal:
        return {"error": ONE_PROPOSAL}
    row = await _find(ctx, order)
    if not row:
        return NOT_FOUND
    a = next((x for x in geo.ADDRESS_SUGGESTIONS if x["label"].lower() == address.strip().lower()), None)
    if not a:
        return {"error": "Address not found"}
    o, shop = row
    if o.payment_status != "unpaid":
        return {"error": {"paid": PAID_ADDRESS, "pending": "This order is being paid"}.get(
            o.payment_status, "Only an unpaid order can change its address")}
    if (o.address, o.lng, o.lat) == (a["label"], a["lng"], a["lat"]):
        return {"error": "The order already goes to this address"}
    try:
        _shop, amount, taxes, duration, _route = await order_actions.plan(d.db, str(o.shop_id),
                                                                          order_actions.AddressIn(**a))
    except ApiError as e:
        return {"error": e.message}
    user = await d.db.get(User, d.user_id)
    card = {"title": "Address change", "orderId": str(o.id), "trackingNumber": o.tracking_number, "shop": shop.name,
            "category": shop.category, "from": o.address, "to": a["label"],
            "now": {"flightMinutes": _minutes(o.duration_s), "total": float(payments.total_usd(o))},
            "new": {"flightMinutes": _minutes(duration), "total": float(o.goods_total + amount + taxes)},
            "takeoffInMinutes": await fleet.takeoff_in_minutes(d.db, user, duration, d.now)}
    payload = {"order": str(o.id), "version": o.version, "address": dict(a)}  # an int version, always
    d.proposal = ("change_address", payload, card)
    return {"result": SHOWN}


async def propose_cancel(ctx: RunContext[Deps],
                         # shadows the `orders` module in here (only _why_not uses it); the name is the model's schema
                         orders: Annotated[list[str], Field(min_length=1, max_length=10)]) -> dict:
    """Propose cancelling 1 to 10 orders: a paid one whose drone has not taken off gets a full refund; an unpaid one is
    dropped, nothing was charged, so no refund. The user sees a card and confirms it with its button; nothing changes
    before that. Orders that cannot be cancelled now are left
    out and listed with the reason. Each item is a tracking number or an order id."""
    d = ctx.deps
    if d.proposal:
        return {"error": ONE_PROPOSAL}
    found = {}
    for ref in orders:
        row = await _find(ctx, ref)
        if not row:
            return NOT_FOUND  # one order that is not the user's: nothing is proposed
        found.setdefault(row[0].id, row)
    take, left_out = [], []
    for o, shop in found.values():
        if reason := _why_not(o, d.now):
            left_out.append({"trackingNumber": o.tracking_number, "reason": reason})
        else:
            take.append((o, shop))
    out = {"notIncluded": left_out} if left_out else {}
    if not take:
        return {"error": "Nothing can be cancelled now"} | out
    lines = [{"orderId": str(o.id), "trackingNumber": o.tracking_number, "shop": s.name, "category": s.category,
              "refund": float(payments.total_usd(o)) if o.payment_status == "paid" else 0.0,
              "paid": o.payment_status == "paid"} for o, s in take]
    card = {"title": "Cancel order" if len(take) == 1 else f"Cancel {len(take)} orders", "orders": lines,
            "totalRefund": sum(x["refund"] for x in lines)}
    d.proposal = ("cancel", {"orders": [x["orderId"] for x in lines],  # unpaid: Confirm never refunds these (#337)
                             "unpaid": [x["orderId"] for x in lines if not x["paid"]]}, card)
    return {"result": SHOWN} | out


async def find_products(ctx: RunContext[Deps], query: str) -> dict:
    """Products whose name contains `query` (1-2 words, e.g. "paracetamol", "t-shirt"; empty = any), at most 5, with
    their variants (size, color, pack…) and, per shop, the price in USD and how many are available now.
    Product names are in English: search with the English word even when the user writes in another language
    ("сухой корм для собак" → "dog food"). propose_add_to_cart takes only a product, variant and shop listed here."""
    d = ctx.deps
    user = await d.db.get(User, d.user_id)
    out = []
    for p, *_ in await catalog.search(d.db, user, query, limit=5):  # the user's own shelves (stock.shelf_owner)
        _, variants = await catalog.product(d.db, user, p.id)
        for v, offers in variants:
            for s, shop, _left, _minutes in offers:
                d.seen_offers[(p.name.lower(), v.label.lower(), shop.name.lower())] = s.id
        out.append({"product": p.name, "category": p.category, "variants": [
            {"variant": v.label, "offers": [{"shop": shop.name, "price": float(s.price), "available": left}
                                            for s, shop, left, _ in offers]} for v, offers in variants]})
    return {"products": out}


async def get_cart(ctx: RunContext[Deps]) -> dict:
    """The user's cart as the cart screen shows it: the shop, the lines (product, variant, unit price, quantity, how
    many are available), the goods total in USD, and `fits` (false: a line wants more than is left). Checkout and
    payment are done on the cart screen."""
    user = await ctx.deps.db.get(User, ctx.deps.user_id)
    return (await cart.get(ctx.deps.db, user)).model_dump(mode="json", by_alias=True)


async def propose_add_to_cart(ctx: RunContext[Deps], product: str, variant: str, shop: str,
                              quantity: Annotated[int, Field(ge=1, le=cart.MAX_QUANTITY)] = 1) -> dict:
    """Propose adding `quantity` of one variant from one shop to the cart: the user sees a card and confirms it with
    its button; nothing changes before that, and nothing is reserved until checkout. `product`, `variant` and `shop`
    exactly as find_products returned them in this message. A cart holds one shop: a card for another shop
    replaces the cart."""
    d = ctx.deps
    if d.proposal:
        return {"error": ONE_PROPOSAL}
    sid = d.seen_offers.get((product.strip().lower(), variant.strip().lower(), shop.strip().lower()))
    if not sid:
        return {"error": "Not one of the products find_products returned: ask the user which product, size, color or "
                         "pack and which shop they want, then call find_products"}
    s, v, p, sh = (await d.db.execute(select(Stock, Variant, Product, Shop).join(Variant, Variant.id == Stock.variant_id)
                                      .join(Product, Product.id == Variant.product_id)
                                      .join(Shop, Shop.id == Stock.shop_id).where(Stock.id == sid))).one()
    mine = await cart.get(d.db, await d.db.get(User, d.user_id))
    current = mine.shop
    replaces = current if current and current.id != str(sh.id) else None
    card = {"title": "Add to cart", "product": p.name, "variant": v.label, "shop": sh.name, "image": p.image,
            "price": float(s.price), "quantity": quantity, "total": float(s.price * quantity),
            "note": "Not reserved until checkout", "replacesCartFrom": replaces and replaces.name,
            "replacesItems": replaces and sum(q for _, q in cart.fingerprint(mine))}  # units the replace removes
    # replace: the shop whose cart the card names; the button replaces that cart only (assistant_actions._add_to_cart)
    d.proposal = ("add_to_cart", {"stock": str(sid), "quantity": quantity, "replace": replaces and replaces.id,
                                         "cart": replaces and cart.fingerprint(mine)}, card)
    return {"result": SHOWN} | ({"replacesCartFrom": replaces.name} if replaces else {})


# sequential: pydantic-ai runs the calls of one response concurrently, and they all share deps.db (one AsyncSession
# must never be used by several tasks). The queries take milliseconds.
TOOLS = [Tool(f, sequential=True)
         for f in (list_orders, get_order_tracking, get_order_payments, list_promos, cancellation_status, search_rules,
                   find_address, propose_address_change, propose_cancel, find_products, get_cart, propose_add_to_cart)]
