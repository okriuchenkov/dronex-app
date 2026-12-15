import json
from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import demo as demo_accounts
from app.auth import CurrentUser, end_session, hash_password, start_session, verify_password
from app.db import SessionDep
from app.errors import ApiError
from app.limits import Rule, client_ip, forgive, hit
from app.models import User
from app.schemas import LoginIn, RegisterIn, Session

router = APIRouter(prefix="/api/auth", tags=["auth"])

REGISTER = Rule("register", 10, timedelta(hours=1), per_ip=True)
# Failed sign-ins: per e-mail from one address, per address, per e-mail from anywhere. Own kinds: the e-mail here is
# not validated, so an "e-mail" equal to someone's IP must not land in that IP's counter.
LOGIN_EMAIL_IP = Rule("login_email_ip", 5, timedelta(minutes=15))
LOGIN_IP = Rule("login_ip", 30, timedelta(minutes=15), per_ip=True)
LOGIN_EMAIL = Rule("login_email", 30, timedelta(hours=1))
DEMO = Rule("demo", 5, timedelta(hours=1), per_ip=True)
DEMO_ALL = Rule("demo_all", 300, timedelta(days=1))  # the whole service: keeps the database small under a flood


@router.post("/register", status_code=201)
async def register(body: RegisterIn, db: SessionDep, request: Request, response: Response) -> Session:
    await hit(db, [(REGISTER, client_ip(request))])
    user = User(name=body.name, email=body.email, password_hash=await hash_password(body.password))
    db.add(user)
    try:
        await db.flush()  # unique e-mail: also settles two concurrent sign-ups
    except IntegrityError:
        raise ApiError(409, "This e-mail is already registered", "email") from None
    await start_session(db, user, response)
    return Session(email=user.email, name=user.name)


@router.post("/login")
async def login(body: LoginIn, db: SessionDep, request: Request, response: Response) -> Session:
    # Before the user lookup and Argon2: over the limit a known and an unknown e-mail get the same answer, as fast.
    ip = client_ip(request)
    tried = await hit(db, [(LOGIN_EMAIL_IP, json.dumps([body.email, ip])), (LOGIN_IP, ip), (LOGIN_EMAIL, body.email)])
    user = await db.scalar(select(User).where(User.email == body.email))
    if not await verify_password(user and user.password_hash, body.password):
        raise ApiError(401, "Wrong e-mail or password")
    await forgive(db, tried)
    await start_session(db, user, response)
    return Session(email=user.email, name=user.name)


@router.post("/demo", status_code=201)
async def demo(db: SessionDep, request: Request, response: Response) -> Session:
    shops = await demo_accounts.catalog(db)  # before the limits: a missing catalog must not use up attempts
    await hit(db, [(DEMO, client_ip(request)), (DEMO_ALL, "all")])  # under a lock: parallel requests cannot pass
    await demo_accounts.purge_old(db)
    user = await demo_accounts.create(db, shops)
    await start_session(db, user, response)  # commits the purge, the user and the data together
    return Session(email=user.email, name=user.name)


@router.post("/logout", status_code=204)
async def logout(db: SessionDep, request: Request, response: Response) -> None:
    await end_session(db, request, response)


@router.get("/session")
async def session(user: CurrentUser) -> Session:
    return Session(email=user.email, name=user.name)

