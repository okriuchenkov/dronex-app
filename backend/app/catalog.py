"""Products and what the user's shelves offer (M6b). A demo guest sees only its own shelf rows, everyone else the
shared ones (stock.shelf_owner)."""
import math
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, stock
from app.geo import distance_km, flight_seconds
from app.models import Order, Product, Shop, Stock, User, Variant
from app.schemas import Api
from app.settings import settings

LIMIT = 50


class ShopRef(Api):  # the shop of an offer or a cart
    id: str
    name: str
    address: str
    category: str

    @classmethod
    def of(cls, shop: Shop) -> "ShopRef":
        return cls(id=str(shop.id), name=shop.name, address=shop.address, category=shop.category)


async def search(db: AsyncSession, user: User, q: str = "", category: str | None = None, limit: int = LIMIT):
    """Products whose name contains `q` that have shelf rows for the user, by name: (product, from price, to price, number of
    shops, the shop's name when one). A product that is out of stock everywhere is listed."""
    like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    query = (select(Product, func.min(Stock.price), func.max(Stock.price), func.count(func.distinct(Stock.shop_id)), func.min(Shop.name))
             .join(Variant, Variant.product_id == Product.id).join(Stock, Stock.variant_id == Variant.id)
             .join(Shop, Shop.id == Stock.shop_id)
             .where(Stock.user_id.is_not_distinct_from(stock.shelf_owner(user)), Product.name.ilike(like, escape="\\"))
             .group_by(Product.id).order_by(Product.name).limit(min(limit, LIMIT)))
    if category:
        query = query.where(Product.category == category)
    return (await db.execute(query)).all()


async def product(db: AsyncSession, user: User, product_id: uuid.UUID):
    """(product, [(variant, [(shelf row, shop, left, flight minutes or None)])]) or None. Offers by price, then shop.
    Flight minutes: from the shop to the address of the user's latest order."""
    p = await db.get(Product, product_id)
    if not p:
        return None
    rows = (await db.execute(
        select(Variant, Stock, Shop).join(Stock, Stock.variant_id == Variant.id).join(Shop, Shop.id == Stock.shop_id)
        .where(Variant.product_id == p.id, Stock.user_id.is_not_distinct_from(stock.shelf_owner(user)))
        .order_by(Stock.price, Shop.name))).all()
    left = await stock.available(db, [s.id for _, s, _ in rows], clock.now())
    to = (await db.execute(select(Order.lng, Order.lat).where(Order.user_id == user.id)
                           .order_by(Order.created_at.desc()).limit(1))).first()
    variants = {v.id: (v, []) for v in await db.scalars(
        select(Variant).where(Variant.product_id == p.id).order_by(Variant.position))}
    for v, s, shop in rows:
        minutes = to and max(1, math.ceil(flight_seconds(distance_km((shop.lng, shop.lat), tuple(to)),
                                                         settings.flight_scale) / 60))
        variants[v.id][1].append((s, shop, left[s.id], minutes or None))
    return p, list(variants.values())
