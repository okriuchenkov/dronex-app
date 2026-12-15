import base64
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select, tuple_

from app import clock
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.models import Order, Shop
from app.orders import delivered_at
from app.routers.orders import OrderOut, out
from app.schemas import Api, Text

router = APIRouter(prefix="/api/history", tags=["history"])


class HistoryOut(Api):
    items: list[OrderOut]
    next_cursor: str | None


def decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        at, oid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        when = datetime.fromisoformat(at)
        if when.tzinfo is None:
            raise ValueError
        return when.astimezone(UTC), uuid.UUID(oid)  # astimezone overflows near year 1 / 9999
    except (ValueError, OverflowError):  # also covers bad base64 and non-UTF-8 bytes
        raise ApiError(422, "Invalid cursor", "cursor") from None


@router.get("")
async def history(user: CurrentUser, db: SessionDep, query: Annotated[Text, Query(max_length=100)] = "",
                  cursor: Annotated[str | None, Query(max_length=200)] = None, limit: Annotated[int, Query(ge=1, le=50)] = 10) -> HistoryOut:
    q = (select(Order, Shop, delivered_at).join(Shop)
         .where(Order.user_id == user.id, delivered_at <= clock.now())
         .order_by(delivered_at.desc(), Order.id.desc()).limit(limit + 1))
    if query.strip():
        q = q.where(Order.tracking_number.icontains(query.strip(), autoescape=True)
                    | Shop.name.icontains(query.strip(), autoescape=True))
    if cursor:
        q = q.where(tuple_(delivered_at, Order.id) < tuple_(*decode(cursor)))
    rows = (await db.execute(q)).all()
    page = rows[:limit]
    nxt = None
    if len(rows) > limit:
        _, _, at = page[-1]
        nxt = base64.urlsafe_b64encode(f"{at.isoformat()}|{page[-1][0].id}".encode()).decode()
    return HistoryOut(items=[out(o, s) for o, s, _ in page], next_cursor=nxt)
