import secrets

from fastapi import APIRouter, Request, WebSocket
from sqlalchemy import delete, or_, select

from app import clock, realtime
from app.auth import CurrentUser, hash_token
from app.db import SessionDep
from app.errors import ApiError
from app.models import AuthSession, RealtimeTicket, User
from app.schemas import Api
from app.settings import settings

router = APIRouter()


class TicketOut(Api):
    ticket: str
    url: str


@router.post("/api/realtime/ticket")
async def ticket(user: CurrentUser, db: SessionDep, request: Request) -> TicketOut:
    """A one-time pass for /ws (through the proxy, with the session cookie): 30 s, only its sha256 is stored, tied to
    the session (the connection is closed when the session goes). The user's spent and dead passes go first."""
    # Lock the user row (the key share the insert's FK check takes anyway), then the session row: the order the account
    # deletion and the e-mail change take them in, so neither deadlocks with us. A parallel logout or deletion waits for
    # our commit, or already won and this is a plain 401 (not an FK 500).
    if not (await db.scalar(select(User.id).where(User.id == user.id).with_for_update(read=True, key_share=True))
            and await db.scalar(select(AuthSession.id).where(AuthSession.id == request.state.session_id)
                                .with_for_update(read=True))):
        raise ApiError(401, "Sign in again")
    token, now = secrets.token_urlsafe(32), clock.now()
    await db.execute(delete(RealtimeTicket).where(
        RealtimeTicket.user_id == user.id, or_(RealtimeTicket.used_at.is_not(None), RealtimeTicket.expires_at <= now)))
    db.add(RealtimeTicket(user_id=user.id, session_id=request.state.session_id, token_hash=hash_token(token),
                          expires_at=now + realtime.TICKET_TTL))
    await db.commit()
    return TicketOut(ticket=token, url=settings.public_ws_url or "ws://localhost:8000/ws")


@router.websocket("/ws")
async def ws(websocket: WebSocket, ticket: str = ""):
    """Origin is checked before this (errors._Boundaries). Any refusal is a close (1008) before accept: no data."""
    ip = realtime.ws_ip(websocket)
    if realtime.ips[ip] >= realtime.PER_IP:  # before the DB: a flood from one address costs nothing
        return await websocket.close(1008)
    ids = await realtime.redeem(ticket)
    conn = ids and realtime.Conn(websocket, *ids, ip)
    if not conn or not realtime.add(conn):
        return await websocket.close(1008)
    try:
        await websocket.accept()
        while (m := await websocket.receive())["type"] != "websocket.disconnect":
            realtime.subscribe(conn, m.get("text"))
    finally:
        realtime.drop(conn)
