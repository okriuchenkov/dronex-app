"""Password reset by a one-time link: a random token, only its sha256 in the DB, 30 minutes, newest only."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Request, Response
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

from app import clock, mail
from app.auth import drop_sessions, hash_password, hash_token, start_session
from app.db import SessionDep, session_factory
from app.errors import ApiError
from app.limits import Rule, client_ip, forgive, hit
from app.models import PasswordReset, User
from app.schemas import ResetConfirmIn, ResetIn, Session
from app.settings import settings

router = APIRouter(prefix="/api/auth/password-reset", tags=["auth"])

TTL = timedelta(minutes=30)
GAP, PER_HOUR = timedelta(seconds=60), 5
INVALID = "This link is invalid or expired"
REQUEST = Rule("reset_request", 10, timedelta(hours=1), per_ip=True)  # all requests, on top of the per-user letter limit
CONFIRM = Rule("reset_confirm", 20, timedelta(minutes=15), per_ip=True)  # failed confirms


@router.post("", status_code=202)
async def request_reset(body: ResetIn, tasks: BackgroundTasks, request: Request) -> Response:
    # All the work, even the user lookup and the limit, runs after the answer: same body and timing for any e-mail.
    tasks.add_task(_send_link, body.email, client_ip(request))
    return Response(status_code=202)


async def _send_link(email: str, ip: str) -> None:
    async with session_factory() as db:
        try:
            await hit(db, [(REQUEST, ip)])
        except ApiError:  # over the limit: silently no letter, the answer was 202 anyway
            return
        # FOR NO KEY UPDATE: concurrent requests for one user queue up here, so the limit cannot be raced;
        # inserts that reference users (sessions, orders, cards) only take KEY SHARE and are not blocked.
        user = await db.scalar(select(User).where(User.email == email).with_for_update(key_share=True))
        if not user:
            return
        now = clock.now()
        recent = (await db.scalars(select(PasswordReset.created_at).where(
            PasswordReset.user_id == user.id, PasswordReset.created_at > now - timedelta(hours=1)))).all()
        if len(recent) >= PER_HOUR or any(t > now - GAP for t in recent):
            return
        token = secrets.token_urlsafe(32)
        db.add(PasswordReset(user_id=user.id, token_hash=hash_token(token), created_at=now, expires_at=now + TTL))
        await db.commit()
    text = (f"Hi {user.name},\n\nTo set a new Dronex password, open this link:\n"
            f"{settings.app_url}/restore/new?token={token}\n\n"
            "The link works once and expires in 30 minutes. "
            "If you did not ask to reset your password, ignore this letter.\n")
    # mail.send is blocking SMTP: off the event loop. Via the module so tests can swap it.
    await run_in_threadpool(mail.send, user.email, "Reset your Dronex password", text)


@router.post("/confirm")
async def confirm_reset(body: ResetConfirmIn, db: SessionDep, request: Request, response: Response) -> Session:
    tried = await hit(db, [(CONFIRM, client_ip(request))])
    h = hash_token(body.token)
    owner = select(PasswordReset.user_id).where(PasswordReset.token_hash == h).scalar_subquery()
    # Lock the user's newest link: of two concurrent confirms the second waits, then sees used_at and fails.
    newest = await db.scalar(select(PasswordReset).where(PasswordReset.user_id == owner)
                             .order_by(PasswordReset.created_at.desc()).limit(1).with_for_update())
    now = clock.now()
    if not newest or newest.token_hash != h or newest.used_at or newest.expires_at <= now:
        raise ApiError(400, INVALID)
    user = await db.get(User, newest.user_id)
    user.password_hash = await hash_password(body.password)
    await db.execute(update(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
                     .values(used_at=now))
    await drop_sessions(db, user.id)
    await start_session(db, user, response)
    await forgive(db, tried)  # after the commit above: committing earlier would free the locked link to a second confirm
    return Session(email=user.email, name=user.name)
