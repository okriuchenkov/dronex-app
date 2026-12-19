"""What is left on a shelf row (M6b): nothing stores it. `quantity` is what the shop has had in total; an order that
holds its goods takes its lines off it. Whatever takes goods or makes a hold last longer calls `lock` first (rows in id
order, then reads the clock); giving goods back needs no shelf lock. Lock order: user, order, shelf rows, fleet."""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order, OrderItem, Stock, User

HOLD = timedelta(minutes=15)


def holding(now: datetime):
    """The one place the stock rule is written: an order holds its goods when paid, or pending (a mono invoice is
    open), or unpaid and not past held_until. Cancelling, cancelled and an expired unpaid order hold nothing."""
    return or_(Order.payment_status.in_(("paid", "pending")),
               and_(Order.payment_status == "unpaid", Order.held_until > now))


def shelf_owner(user: User) -> uuid.UUID | None:
    """Whose shelves the user buys from: a demo account its own, everyone else the shared ones (None)."""
    return user.id if user.is_demo else None


async def available(db: AsyncSession, stock_ids, now: datetime, exclude_order: uuid.UUID | None = None) -> dict[uuid.UUID, int]:
    """quantity minus the holding orders' lines, per shelf row (exclude_order: not counting that order)."""
    held = (select(OrderItem.stock_id, func.sum(OrderItem.quantity).label("n"))
            .join(Order, Order.id == OrderItem.order_id)
            .where(holding(now), OrderItem.stock_id.in_(stock_ids), Order.id.is_distinct_from(exclude_order))
            .group_by(OrderItem.stock_id).subquery())
    rows = await db.execute(select(Stock.id, Stock.quantity - func.coalesce(held.c.n, 0))
                            .outerjoin(held, held.c.stock_id == Stock.id).where(Stock.id.in_(stock_ids)))
    return {i: n for i, n in rows}


async def lock(db: AsyncSession, stock_ids) -> list[Stock]:
    """The shelf rows, locked till commit in id order, fresh from the database."""
    return list(await db.scalars(select(Stock).where(Stock.id.in_(sorted(set(stock_ids)))).order_by(Stock.id)
                                 .with_for_update().execution_options(populate_existing=True)))
