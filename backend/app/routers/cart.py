import uuid
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import delete

from app import cart
from app.auth import CurrentUser
from app.cart import CartOut
from app.db import SessionDep
from app.models import CartItem
from app.schemas import Api

router = APIRouter(prefix="/api/cart", tags=["cart"])
Quantity = Annotated[int, Field(ge=1, le=cart.MAX_QUANTITY, strict=True)]  # strict: no 1.5, "2" or true


class AddIn(Api):
    stock_id: uuid.UUID
    quantity: Quantity
    replace: bool = False  # empty a cart of another shop first


class QuantityIn(Api):
    quantity: Quantity


@router.get("")
async def get_cart(user: CurrentUser, db: SessionDep) -> CartOut:
    return await cart.get(db, user)


@router.post("/items")
async def add_item(body: AddIn, user: CurrentUser, db: SessionDep) -> CartOut:
    return await cart.add(db, user, body.stock_id, body.quantity, body.replace)


@router.patch("/items/{line_id}")
async def set_quantity(line_id: uuid.UUID, body: QuantityIn, user: CurrentUser, db: SessionDep) -> CartOut:
    await cart.lock(db, user)
    (await cart.own_line(db, user, line_id)).quantity = body.quantity
    await db.commit()
    return await cart.get(db, user)


@router.delete("/items/{line_id}")
async def remove_item(line_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> CartOut:
    await cart.lock(db, user)
    await db.delete(await cart.own_line(db, user, line_id))
    await db.commit()
    return await cart.get(db, user)


@router.delete("")
async def empty(user: CurrentUser, db: SessionDep) -> CartOut:
    await cart.lock(db, user)
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    return await cart.get(db, user)
