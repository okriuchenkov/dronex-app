import uuid
from datetime import timedelta

from fastapi import APIRouter, Request
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser, drop_sessions, verify_password
from app.db import SessionDep
from app.errors import ApiError
from app.limits import Rule, forgive, hit
from app.models import User
from app.schemas import Api, Email, Name, Password

router = APIRouter(prefix="/api/me", tags=["me"])
CURRENT_PASSWORD = Rule("current_password", 5, timedelta(minutes=15))  # failed checks per user


class UserOut(Api):
    id: uuid.UUID
    name: str
    email: str
    city: str
    avatar_url: str


class MeIn(Api):  # other fields (city, avatar, id) are server-owned and ignored
    name: Name | None = None
    email: Email | None = None
    current_password: Password | None = None  # required only when the e-mail really changes


def _out(user: User) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)


@router.get("")
async def me(user: CurrentUser) -> UserOut:
    return _out(user)


@router.patch("")
async def update_me(body: MeIn, user: CurrentUser, db: SessionDep, request: Request) -> UserOut:
    # body.email is normalized like sign-up (NFC, trimmed, lower case), so another case of the same address is no change
    new_email = body.email is not None and body.email != user.email
    # the password goes first: a wrong one must not reveal whether the new address is taken
    if new_email:
        tried = await hit(db, [(CURRENT_PASSWORD, str(user.id))])
        if not await verify_password(user.password_hash, body.current_password or ""):
            raise ApiError(400, "Wrong password", "currentPassword")
        await forgive(db, tried)
    if body.name is not None:
        user.name = body.name
    try:
        if new_email:
            user.email = body.email
            await drop_sessions(db, user.id, keep=request)  # a stolen session must not outlive the address change
        await db.commit()  # unique e-mail settles the race with a concurrent sign-up too
    except IntegrityError:
        raise ApiError(409, "This e-mail is already registered", "email") from None
    return _out(user)
