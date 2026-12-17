"""Passwords (Argon2id) and cookie sessions (random token, only its sha256 in the DB)."""
import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from fastapi import Depends, Request, Response
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool

from app import clock
from app.db import SessionDep
from app.errors import ApiError
from app.models import AuthSession, User
from app.settings import settings

COOKIE = "dronex_session"
TTL = timedelta(days=30)

hasher = PasswordHasher()  # defaults: Argon2id
# Unknown e-mails are checked against this, so a miss costs as much time as a wrong password.
_DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))


async def hash_password(password: str) -> str:
    return await run_in_threadpool(hasher.hash, password)  # CPU-heavy: keep it off the event loop


async def verify_password(password_hash: str | None, password: str) -> bool:
    def check() -> bool:
        try:
            return hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
        except Exception:  # mismatch, broken hash, unencodable input: fail closed, never 500
            return False
    return await run_in_threadpool(check)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start_session(db: SessionDep, user: User, response: Response) -> None:
    # The user row first (the key share the insert's FK check takes anyway), then sessions: the order the account
    # deletion and the e-mail change lock them in, so a login racing them cannot deadlock. A deletion that won: 401.
    if not await db.scalar(select(User.id).where(User.id == user.id).with_for_update(read=True, key_share=True)):
        raise ApiError(401, "Sign in again")
    token = secrets.token_urlsafe(32)
    await db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= clock.now()))
    db.add(AuthSession(user_id=user.id, token_hash=hash_token(token), expires_at=clock.now() + TTL))
    await db.commit()
    response.set_cookie(COOKIE, token, max_age=int(TTL.total_seconds()), path="/", httponly=True, samesite="lax",
                        secure=settings.session_cookie_secure)


async def drop_sessions(db: SessionDep, user_id: uuid.UUID, keep: Request | None = None) -> None:
    """Delete the user's sessions except the one in `keep`'s cookie. Does not commit."""
    q = delete(AuthSession).where(AuthSession.user_id == user_id)
    if keep is not None and (token := keep.cookies.get(COOKIE)):
        q = q.where(AuthSession.token_hash != hash_token(token))
    await db.execute(q)


async def end_session(db: SessionDep, request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        await db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=settings.session_cookie_secure)


async def current_user(db: SessionDep, request: Request) -> User:
    token = request.cookies.get(COOKIE)
    row = token and (await db.execute(
        select(AuthSession, User).join(User).where(AuthSession.token_hash == hash_token(token)))).first()
    if not row:
        raise ApiError(401, "Sign in again")
    session, user = row
    if session.expires_at <= clock.now():
        await db.delete(session)
        await db.commit()
        raise ApiError(401, "Sign in again")
    request.state.session_id = session.id  # realtime tickets are tied to the session
    return user


CurrentUser = Annotated[User, Depends(current_user)]
