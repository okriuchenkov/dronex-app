from fastapi import APIRouter
from sqlalchemy import select

from app.auth import CurrentUser
from app.db import SessionDep
from app.geo import ADDRESS_SUGGESTIONS
from app.models import Shop
from app.schemas import Api

router = APIRouter(prefix="/api", tags=["shops"])


class ShopOut(Api):
    id: str
    name: str
    category: str
    address: str


class Suggestion(Api):
    label: str
    lng: float
    lat: float


@router.get("/shops")
async def shops(_: CurrentUser, db: SessionDep) -> list[ShopOut]:
    rows = await db.scalars(select(Shop).order_by(Shop.name))
    return [ShopOut(id=str(s.id), name=s.name, category=s.category, address=s.address) for s in rows]


@router.get("/addresses/suggest")
async def suggest(_: CurrentUser, q: str = "") -> list[Suggestion]:
    q = q.strip().lower()
    return [Suggestion(**a) for a in ADDRESS_SUGGESTIONS if q in a["label"].lower()][:5]
