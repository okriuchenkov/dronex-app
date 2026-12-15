import uuid

from fastapi import APIRouter
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.models import User
from app.schemas import Api, Email, Name

router = APIRouter(prefix="/api/me", tags=["me"])


class UserOut(Api):
    id: uuid.UUID
    name: str
    email: str
    city: str
    avatar_url: str


class MeIn(Api):  # other fields (city, avatar, id) are server-owned and ignored
    name: Name | None = None
    email: Email | None = None


def _out(user: User) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)


@router.get("")
async def me(user: CurrentUser) -> UserOut:
    return _out(user)


@router.patch("")
async def update_me(body: MeIn, user: CurrentUser, db: SessionDep) -> UserOut:
    if body.name is not None:
        user.name = body.name
    if body.email is not None:
        user.email = body.email  # normalized like sign-up: NFC, trimmed, lower case
    try:
        await db.commit()  # unique e-mail settles the race with a concurrent sign-up too
    except IntegrityError:
        raise ApiError(409, "This e-mail is already registered", "email") from None
    return _out(user)
