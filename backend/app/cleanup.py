import logging
from datetime import timedelta

from sqlalchemy import delete

from app import clock
from app.db import session_factory
from app.models import Attempt, AuthSession, PasswordReset

log = logging.getLogger(__name__)
KEEP = timedelta(days=1)


async def run() -> dict[str, int]:
    """Delete expired sessions and reset links, and attempts older than a day. Live rows stay."""
    now = clock.now()
    stmts = {
        "auth_sessions": delete(AuthSession).where(AuthSession.expires_at < now),
        # a link lives 30 minutes, so one created a day ago is dead whether used or not
        "password_resets": delete(PasswordReset).where(PasswordReset.created_at < now - KEEP),
        "attempts": delete(Attempt).where(Attempt.created_at < now - KEEP),
    }
    async with session_factory() as s:
        removed = {t: (await s.execute(q)).rowcount for t, q in stmts.items()}
        await s.commit()
    log.info("cleanup removed %s", removed)
    return removed


async def run_safely() -> None:
    try:
        await run()
    except Exception:
        log.exception("cleanup failed; continuing startup")
