import logging
from datetime import datetime, timedelta

from sqlalchemy import Delete, delete

from app import assistant_actions, clock
from app.db import session_factory
from app.models import Attempt, AuthSession, PasswordReset, RealtimeTicket, User

log = logging.getLogger(__name__)
KEEP = timedelta(days=1)


def old_demo_users(now: datetime) -> Delete:
    """"Try demo" accounts live a day; their orders, cards and sessions go with them (FK cascade)."""
    return delete(User).where(User.is_demo, User.created_at < now - KEEP)


async def run() -> dict[str, int]:
    """Delete expired sessions and reset links, attempts and demo users older than a day, and
    LangGraph threads with no live action. Live rows stay."""
    now = clock.now()
    stmts = {
        "auth_sessions": delete(AuthSession).where(AuthSession.expires_at < now),
        # a link lives 30 minutes, so one created a day ago is dead whether used or not
        "password_resets": delete(PasswordReset).where(PasswordReset.created_at < now - KEEP),
        "attempts": delete(Attempt).where(Attempt.created_at < now - KEEP),
        "demo_users": old_demo_users(now),
        "realtime_tickets": delete(RealtimeTicket).where(RealtimeTicket.expires_at < now - KEEP),
    }
    async with session_factory() as s:
        removed = {t: (await s.execute(q)).rowcount for t, q in stmts.items()}
        await s.commit()
    removed["assistant_threads"] = await assistant_actions.sweep()  # after the users: a deleted account's threads go too
    log.info("cleanup removed %s", removed)
    return removed


async def run_safely() -> None:
    try:
        await run()
    except Exception:
        log.exception("cleanup failed; continuing startup")
