from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser, end_session, hash_password, start_session, verify_password
from app.db import SessionDep
from app.errors import ApiError
from app.models import User
from app.schemas import LoginIn, RegisterIn, ResetIn, Session

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=201)
async def register(body: RegisterIn, db: SessionDep, response: Response) -> Session:
    user = User(name=body.name, email=body.email, password_hash=await hash_password(body.password))
    db.add(user)
    try:
        await db.flush()  # unique e-mail: also settles two concurrent sign-ups
    except IntegrityError:
        raise ApiError(409, "This e-mail is already registered", "email") from None
    await start_session(db, user, response)
    return Session(email=user.email, name=user.name)


@router.post("/login")
async def login(body: LoginIn, db: SessionDep, response: Response) -> Session:
    user = await db.scalar(select(User).where(User.email == body.email))
    if not await verify_password(user and user.password_hash, body.password):
        raise ApiError(401, "Wrong e-mail or password")
    await start_session(db, user, response)
    return Session(email=user.email, name=user.name)


@router.post("/logout", status_code=204)
async def logout(db: SessionDep, request: Request, response: Response) -> None:
    await end_session(db, request, response)


@router.get("/session")
async def session(user: CurrentUser) -> Session:
    return Session(email=user.email, name=user.name)


@router.post("/password-reset", status_code=202)
async def password_reset(body: ResetIn) -> Response:
    """Stub as in M1: the same answer for any e-mail, no letter is sent."""
    return Response(status_code=202)
