import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, Header, Request
from sqlalchemy import select

from app import mono, payments
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.models import Order, Payment
from app.schemas import Api

router = APIRouter(prefix="/api/payments", tags=["payments"])


class PaymentOut(Api):
    id: str
    order_id: str
    tracking_number: str
    provider: str
    kind: str
    status: str
    amount_usd: float
    amount_uah: float | None
    card_last4: str | None
    created_at: datetime


@router.get("")
async def list_payments(user: CurrentUser, db: SessionDep) -> list[PaymentOut]:
    """The user's payments and refunds, newest first."""
    # ponytail: no paging, a user has tens of transactions; add a limit like /api/history if that grows.
    rows = await db.execute(select(Payment, Order.tracking_number).join(Order).where(Payment.user_id == user.id)
                            .order_by(Payment.created_at.desc(), Payment.id))
    return [PaymentOut(id=str(p.id), order_id=str(p.order_id), tracking_number=t, provider=p.provider, kind=p.kind,
                       status=p.status, amount_usd=p.amount_usd,
                       amount_uah=None if p.amount_uah_kop is None else p.amount_uah_kop / 100,
                       card_last4=p.card_last4, created_at=p.created_at) for p, t in rows]


@router.post("/mono/webhook")
async def mono_webhook(request: Request, db: SessionDep, x_sign: str = Header("")) -> dict:
    """mono's webhook (through the site's proxy, no session). Only a body signed by mono changes anything; the
    signature is over the raw bytes. 200 = handled (mono stops retrying); the body is never logged."""
    body = await request.body()
    try:
        ok = await asyncio.to_thread(mono.verify, body, x_sign)
    except mono.MonoError:
        raise ApiError(503, "Try again") from None  # mono's key is out of reach: mono retries, reconcile() backs up
    if not ok:
        raise ApiError(400, "Invalid signature")
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    await payments.apply_mono(db, data)
    await db.commit()
    return {"ok": True}
