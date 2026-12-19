"""Money of an order: its total and its transactions (models.Payment); mono's word on them (apply_mono)."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, fleet, mono
from app.db import session_factory
from app.models import Order, Payment, PromoRedemption
from app.settings import settings

log = logging.getLogger(__name__)
INVOICE_VALIDITY_S = 15 * 60  # mono's page lives this long; then the invoice expires and reconcile() frees the order
CHECK_AFTER_S = 15  # the return page asks mono itself if no webhook came in this time; and no more often
RECONCILE_AFTER_S = 60  # reconcile() asks about invoices that were quiet this long
PAID_CHECK_AFTER_S = 10 * 60  # ...and about paid ones this rarely: a refund we did not hear of (#184)
PAID_CHECK_FOR = timedelta(hours=24)  # ...for this long after payment
CLOSED = ("failure", "expired")  # mono's final "not paid" statuses of an invoice


def total_usd(order: Order) -> Decimal:
    """What the customer pays: the goods (M6b, at their checkout prices), delivery minus the promo discount, plus taxes.
    goods_total is None only on an order not yet flushed (its default is 0)."""
    return (order.goods_total or 0) + order.amount - order.discount + order.taxes


def uah_rate() -> Decimal:
    return Decimal(str(settings.mono_uah_per_usd))


def uah_kop(usd: Decimal) -> int:
    """mono takes UAH in kopiyky at the fixed rate: $12.34 at 41.5 → 51211."""
    return int((usd * uah_rate() * 100).quantize(Decimal(1), ROUND_HALF_UP))


def _when(value) -> datetime | None:
    try:
        d = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


async def apply_mono(db: AsyncSession, data: dict) -> None:
    """The only way mono's data (a signed webhook or an invoice status answer) changes an order; the caller commits.
    Idempotent and in order: mono does not keep the order of webhooks, the newest modifiedDate wins, older news is
    dropped. All changes of an order and its transactions happen under its row lock."""
    inv = data.get("invoiceId") if isinstance(data, dict) else None
    order = inv and await db.scalar(select(Order).join(Payment).where(Payment.invoice_id == inv)
                                    .with_for_update(of=Order).execution_options(populate_existing=True))
    if not order:
        return
    p = await db.scalar(select(Payment).where(Payment.invoice_id == inv).execution_options(populate_existing=True))
    modified, status = _when(data.get("modifiedDate")), data.get("status")
    if not isinstance(status, str) or (modified and p.provider_modified_at and modified < p.provider_modified_at):
        return
    if p.provider_modified_at and not modified:  # cannot be placed after what we know: older news, as far as we can tell
        return
    current = p.status not in CLOSED  # a pending order has one open invoice; its older, closed ones change nothing
    if p.status not in ("success", "reversed") or status == "reversed":  # money taken stays taken, refunded stays
        p.status = status  # refunded: mono sends other invoice statuses while a refund goes on (#148)
    p.provider_modified_at = modified or p.provider_modified_at
    pan = str((data.get("paymentInfo") or {}).get("maskedPan") or "")
    if pan[-4:].isdigit():
        p.card_last4 = pan[-4:]
    now = clock.now()
    if order.payment_status == "pending" and current:
        if status == "success":
            await fleet.launch(db, order, now)
        elif status in ("failure", "expired"):  # can be paid again; the held promo is free again
            order.payment_status, order.discount, order.promo_id = "unpaid", 0, None
            await db.execute(delete(PromoRedemption).where(PromoRedemption.order_id == order.id))
    refund = await db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.kind == "refund"))
    items = [c for c in data.get("cancelList") or [] if isinstance(c, dict)]
    if refund:
        item = next((c for c in items if c.get("extRef") == str(refund.id)), {})
    else:  # a full refund with no row of ours: from mono's merchant page, or the API died before cancel() committed
        item = next((c for c in items if c.get("status") == "success" and p.amount_uah_kop
                     and c.get("amount") == p.amount_uah_kop), {})
    outcome = "success" if status == "reversed" else item.get("status")
    if outcome in ("success", "failure") and order.payment_status != "unpaid":
        if refund is None:  # reversed by mono without our cancel (e.g. from mono's merchant page)
            refund = Payment(order_id=order.id, user_id=order.user_id, provider="mono", kind="refund",
                             amount_usd=p.amount_usd, amount_uah_kop=p.amount_uah_kop, created_at=now)
            db.add(refund)
        refund.status = outcome  # "failure" is shown as "Refund failed"; the order stays cancelled either way
        order.payment_status = "cancelled"
        if outcome == "success":  # a refund (not a same-day reverse) leaves mono's invoice "success": ours is refunded
            p.status = "reversed"


async def refresh(db: AsyncSession, invoice_id: str) -> None:
    """Ask mono about the invoice and apply the answer (a webhook may have been lost). Raises mono.MonoError."""
    await db.execute(update(Payment).where(Payment.invoice_id == invoice_id).values(updated_at=clock.now()))
    await db.commit()  # the question counts even if mono does not answer: no tighter loop than CHECK_AFTER_S
    data = await asyncio.to_thread(mono.invoice_status, invoice_id)
    await apply_mono(db, data)
    await db.commit()


async def reconcile() -> None:
    """Ask mono about invoices stuck in between (paying or refunding) and quiet for a minute, and about paid ones
    (a day long, every 10 minutes) that mono may have refunded without a webhook. One failure stops nothing."""
    now = clock.now()
    async with session_factory() as db:
        stuck = (await db.scalars(select(Payment.invoice_id).join(Order).where(
            Payment.provider == "mono", Payment.kind == "payment", or_(
                and_(Payment.status.not_in(CLOSED), Order.payment_status.in_(("pending", "cancelling")),
                     Payment.updated_at <= now - timedelta(seconds=RECONCILE_AFTER_S)),
                and_(Payment.status == "success", Order.payment_status == "paid", Order.paid_at >= now - PAID_CHECK_FOR,
                     Payment.updated_at <= now - timedelta(seconds=PAID_CHECK_AFTER_S)))))).all()
    for inv in stuck:
        try:
            async with session_factory() as db:
                await refresh(db, inv)
        except Exception as e:  # the type only: no token, no mono answer
            log.warning("mono reconcile of an invoice failed: %s", type(e).__name__)


async def reconcile_forever() -> None:
    """At startup and every minute (lifespan task): webhooks lost while the API slept still land."""
    while True:
        if settings.mono_token:
            try:
                await reconcile()
            except Exception as e:
                log.warning("mono reconcile failed: %s", type(e).__name__)
        await asyncio.sleep(RECONCILE_AFTER_S)
