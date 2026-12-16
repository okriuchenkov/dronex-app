import secrets

from fastapi import APIRouter, WebSocket

from app import clock, realtime
from app.auth import CurrentUser, hash_token
from app.db import SessionDep
from app.models import RealtimeTicket
from app.schemas import Api
from app.settings import settings

router = APIRouter()


class TicketOut(Api):
    ticket: str
    url: str


@router.post("/api/realtime/ticket")
async def ticket(user: CurrentUser, db: SessionDep) -> TicketOut:
    """A one-time pass for /ws (through the proxy, with the session cookie): 30 s, only its sha256 is stored."""
    token = secrets.token_urlsafe(32)
    db.add(RealtimeTicket(user_id=user.id, token_hash=hash_token(token), expires_at=clock.now() + realtime.TICKET_TTL))
    await db.commit()
    return TicketOut(ticket=token, url=settings.public_ws_url or "ws://localhost:8000/ws")


@router.websocket("/ws")
async def ws(websocket: WebSocket, ticket: str = ""):
    """Origin is checked before this (errors._Boundaries). Any refusal is a close (1008) before accept: no data."""
    ip = realtime.ws_ip(websocket)
    if realtime.ips[ip] >= realtime.PER_IP:  # before the DB: a flood from one address costs nothing
        return await websocket.close(1008)
    user_id = await realtime.redeem(ticket)
    conn = user_id and realtime.Conn(websocket, user_id, ip)
    if not conn or not realtime.add(conn):
        return await websocket.close(1008)
    try:
        await websocket.accept()
        while (m := await websocket.receive())["type"] != "websocket.disconnect":
            realtime.subscribe(conn, m.get("text"))
    finally:
        realtime.drop(conn)
