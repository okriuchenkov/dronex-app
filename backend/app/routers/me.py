import uuid
from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app import clock, orders
from app.auth import CurrentUser, drop_sessions, end_session, verify_password
from app.db import SessionDep
from app.errors import ApiError
from app.limits import Rule, forgive, hit
from app.models import Order, User
from app.schemas import Api, Email, Name, Password

router = APIRouter(prefix="/api/me", tags=["me"])
PROCESSING = "A payment is still being processed. Try again in a few minutes."
CURRENT_PASSWORD = Rule("current_password", 5, timedelta(minutes=15))  # failed checks per user


class UserOut(Api):
    id: uuid.UUID
    name: str
    email: str
    city: str
    avatar_url: str
    is_demo: bool


class MeIn(Api):  # other fields (city, avatar, id) are server-owned and ignored
    name: Name | None = None
    email: Email | None = None
    current_password: Password | None = None  # required only when the e-mail really changes


class DeleteIn(Api):
    current_password: Password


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


@router.post("/delete", status_code=204)
async def delete_me(body: DeleteIn, user: CurrentUser, db: SessionDep, request: Request, response: Response) -> None:
    """Delete the account for good: the user row, and by ON DELETE CASCADE every row of the user (payments are in
    test mode, no history is kept). Refused while money or a drone is on the move."""
    if user.is_demo:  # "Try demo" accounts go by themselves after a day (app/demo.py)
        raise ApiError(403, "The demo account cannot be deleted", code="demo_account")
    tried = await hit(db, [(CURRENT_PASSWORD, str(user.id))])
    if not await verify_password(user.password_hash, body.current_password):  # before any lock: Argon2 is slow
        raise ApiError(400, "Wrong password", "currentPassword")
    await forgive(db, tried)
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())  # no new orders, cards or payments
    # NOWAIT: a payment holds its order's lock and then needs the user row (the FK check of its new rows); waiting for
    # it here, holding the user row, would deadlock. A locked order is a payment or a refund at work: the same 409.
    try:
        locked = await db.scalars(select(Order).where(Order.user_id == user.id).with_for_update(nowait=True)
                                  .execution_options(populate_existing=True))
    except DBAPIError as e:
        if getattr(e.orig, "pgcode", None) != "55P03":  # lock_not_available
            raise
        raise ApiError(409, PROCESSING) from None
    now = clock.now()
    statuses = {orders.status(o, now) for o in locked}
    if statuses & {"payment_pending", "cancelling"}:
        raise ApiError(409, PROCESSING)
    if "in_progress" in statuses:
        raise ApiError(409, "You have a delivery on the way. Cancel it or wait until it arrives.")
    await db.execute(delete(User).where(User.id == user.id))
    await end_session(db, request, response)  # commits; clears the cookie as logout does
