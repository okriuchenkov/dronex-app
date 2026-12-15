from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from app import clock
from app.auth import CurrentUser
from app.db import SessionDep
from app.models import Promo, PromoRedemption, Shop
from app.schemas import Api

router = APIRouter(prefix="/api/promos", tags=["promos"])


class PromoOut(Api):
    id: str
    shop: str
    title: str
    discount_percent: int
    valid_from: date
    valid_to: date
    logo: str
    used: bool


@router.get("")
async def promos(user: CurrentUser, db: SessionDep) -> list[PromoOut]:
    today = clock.today()
    used = Promo.id.in_(select(PromoRedemption.promo_id).where(PromoRedemption.user_id == user.id))
    rows = await db.execute(select(Promo, Shop.name, used).join(Shop)
                            .where(Promo.valid_from <= today, Promo.valid_to >= today).order_by(Shop.name, Promo.title))
    return [PromoOut(id=str(p.id), shop=shop, title=p.title, discount_percent=p.discount_percent,
                     valid_from=p.valid_from, valid_to=p.valid_to, logo=p.logo, used=u) for p, shop, u in rows]
