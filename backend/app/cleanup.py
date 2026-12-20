import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app import assistant_actions, clock
from app.db import Base, session_factory
from app.models import Attempt, AuthSession, Order, PasswordReset, RealtimeTicket, User

log = logging.getLogger(__name__)
KEEP = timedelta(days=1)


# The tables with a user_id foreign key: every row the deletion of a user reaches (cascade or SET NULL) is in one of
# them, except order lines, reached through the orders and locked by no other path (inserted at checkout, never updated)
OWNED = [t for t in Base.metadata.sorted_tables if "user_id" in t.c and t.c.user_id.references(User.__table__.c.id)]


async def old_demo_users(db: AsyncSession, now: datetime) -> int:
    """"Try demo" accounts live a day; every row of theirs goes with them (FK cascade). Does not commit.
    Never waits for a row lock (#349): a payment, refund, breakdown or chat turn holds a row of the account (an order,
    a drone, an action) and then needs the users row or another row of it, so the cascade waiting for that row would
    deadlock. The users rows, then every row the cascade deletes, are locked FOR UPDATE SKIP LOCKED; an account with a
    row locked elsewhere is skipped until a later run, the rest are deleted. Nothing then waits on the trigger order.
    Their orders (and with them the order lines) go in a statement of their own before the users (#360): in one
    statement, a stock.user_id cascade fired before the orders.user_id one would meet the NO ACTION check of
    order_items.stock_id with the lines still there."""
    ids = set(await db.scalars(select(User.id).where(User.is_demo, User.created_at < now - KEEP)
                               .with_for_update(skip_locked=True)))
    for t in OWNED:
        if not ids:
            return 0
        key = tuple_(*t.primary_key)
        mine = select(*t.primary_key).where(t.c.user_id.in_(list(ids))).with_for_update(skip_locked=True)
        ids -= set(await db.scalars(select(t.c.user_id).where(t.c.user_id.in_(list(ids)), key.not_in(mine))))
    if not ids:
        return 0
    await db.execute(delete(Order).where(Order.user_id.in_(list(ids))))
    return (await db.execute(delete(User).where(User.id.in_(list(ids))))).rowcount


async def run() -> dict[str, int]:
    """Delete expired sessions and reset links, attempts and demo users older than a day, and
    LangGraph threads with no live action. Live rows stay."""
    now = clock.now()
    stmts = {
        "auth_sessions": delete(AuthSession).where(AuthSession.expires_at < now),
        # a link lives 30 minutes, so one created a day ago is dead whether used or not
        "password_resets": delete(PasswordReset).where(PasswordReset.created_at < now - KEEP),
        "attempts": delete(Attempt).where(Attempt.created_at < now - KEEP),
        "realtime_tickets": delete(RealtimeTicket).where(RealtimeTicket.expires_at < now - KEEP),
    }
    async with session_factory() as s:
        removed = {t: (await s.execute(q)).rowcount for t, q in stmts.items()}
        removed["demo_users"] = await old_demo_users(s, now)
        await s.commit()
    removed["assistant_threads"] = await assistant_actions.sweep()  # after the users: a deleted account's threads go too
    log.info("cleanup removed %s", removed)
    return removed


async def run_safely() -> None:
    try:
        await run()
    except Exception:
        log.exception("cleanup failed; continuing startup")
