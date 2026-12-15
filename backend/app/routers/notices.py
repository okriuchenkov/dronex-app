from datetime import datetime

from fastapi import APIRouter, Response
from sqlalchemy import select

from app import clock
from app.auth import CurrentUser
from app.db import SessionDep
from app.models import Order
from app.orders import delivered_at
from app.schemas import Api

router = APIRouter(prefix="/api/notices", tags=["notices"])


class NoticeOut(Api):
    id: str
    title: str
    body: str
    created_at: datetime
    read: bool
    order_id: str


async def notices(user: CurrentUser, db: SessionDep) -> list[NoticeOut]:
    q = select(Order, delivered_at).where(Order.user_id == user.id, delivered_at <= clock.now())
    if user.notices_cleared_at:
        q = q.where(delivered_at > user.notices_cleared_at)
    rows = await db.execute(q.order_by(delivered_at.desc(), Order.id.desc()))
    return [NoticeOut(id=str(o.id), title="Your Shipping Delivered", body=f"Order {o.tracking_number}", created_at=at,
                      read=bool(user.notices_read_at and at <= user.notices_read_at), order_id=str(o.id))
            for o, at in rows]


@router.get("")
async def list_notices(user: CurrentUser, db: SessionDep) -> list[NoticeOut]:
    return await notices(user, db)


@router.get("/unread-count")
async def unread_count(user: CurrentUser, db: SessionDep) -> dict[str, int]:
    return {"count": sum(not n.read for n in await notices(user, db))}


@router.post("/read", status_code=204)
async def mark_read(user: CurrentUser, db: SessionDep) -> Response:
    user.notices_read_at = clock.now()
    await db.commit()
    return Response(status_code=204)


@router.post("/clear", status_code=204)
async def clear(user: CurrentUser, db: SessionDep) -> Response:
    user.notices_cleared_at = clock.now()
    await db.commit()
    return Response(status_code=204)
