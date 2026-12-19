from typing import Annotated

from fastapi import APIRouter, Query

from app import catalog
from app.catalog import ShopRef
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import ApiError
from app.order_actions import parse_id
from app.schemas import Api

router = APIRouter(prefix="/api", tags=["catalog"])


class ProductOut(Api):
    id: str
    name: str
    category: str
    image: str
    from_price: float
    to_price: float  # the highest shelf price: equal to from_price when there is one price
    shop_count: int
    shop_name: str | None  # the shop's name when only one sells it


class OfferOut(Api):
    stock_id: str
    shop: ShopRef
    price: float
    available: int
    flight_minutes: int | None  # to the address of the user's latest order; null without one


class VariantOut(Api):
    id: str
    label: str
    values: dict[str, str]
    offers: list[OfferOut]


class ProductDetail(Api):
    id: str
    name: str
    category: str
    description: str
    image: str
    options: list[str]
    variants: list[VariantOut]


@router.get("/products")
async def products(user: CurrentUser, db: SessionDep, q: Annotated[str, Query(max_length=100)] = "",
                   category: Annotated[str | None, Query(max_length=30)] = None) -> list[ProductOut]:
    return [ProductOut(id=str(p.id), name=p.name, category=p.category, image=p.image, from_price=price,
                       to_price=top, shop_count=n, shop_name=shop if n == 1 else None)
            for p, price, top, n, shop in await catalog.search(db, user, q, category)]


@router.get("/products/{product_id}")
async def product(product_id: str, user: CurrentUser, db: SessionDep) -> ProductDetail:
    pid = parse_id(product_id)
    found = pid and await catalog.product(db, user, pid)
    if not found:
        raise ApiError(404, "Product not found")
    p, variants = found
    return ProductDetail(
        id=str(p.id), name=p.name, category=p.category, description=p.description, image=p.image, options=p.options,
        variants=[VariantOut(id=str(v.id), label=v.label, values=v.values, offers=[
            OfferOut(stock_id=str(s.id), shop=ShopRef.of(shop),
                     price=s.price, available=left, flight_minutes=minutes) for s, shop, left, minutes in offers])
            for v, offers in variants])
