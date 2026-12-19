import uuid
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import delete, func, select

from app import cart, clock, stock
from app.auth import CurrentUser
from app.cart import CartOut
from app.db import SessionDep
from app.errors import ApiError
from app.models import CartItem, Order, OrderItem, Product, Stock, Variant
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


@router.post("/another-buyer")
async def another_buyer(user: CurrentUser, db: SessionDep) -> CartOut:
    """Demo accounts only ("Simulate: another buyer takes the last ones"): the cart's first line as the cart lists it,
    on the guest's own shelves, becomes short by one. Locks: the user's row, then that one shelf row, then the clock. The
    quantity only goes down and never under what holding orders have, so nothing held changes."""
    if not user.is_demo:
        raise ApiError(403, "Only a demo account can simulate another buyer", code="demo_only")
    await cart.lock(db, user)
    line = await db.scalar(select(CartItem).join(Stock, Stock.id == CartItem.stock_id)
                           .join(Variant, Variant.id == Stock.variant_id).join(Product, Product.id == Variant.product_id)
                           .where(CartItem.user_id == user.id, Stock.user_id == user.id)
                           .order_by(Product.name, Variant.position).limit(1))  # as cart.get lists it
    if not line:
        await db.rollback()
        raise ApiError(409, "The cart is empty")
    [row] = await stock.lock(db, [line.stock_id])
    held = await db.scalar(select(func.coalesce(func.sum(OrderItem.quantity), 0)).join(Order, Order.id == OrderItem.order_id)
                           .where(OrderItem.stock_id == row.id, stock.holding(clock.now())))
    row.quantity = max(held, min(row.quantity, held + line.quantity - 1))
    await db.commit()
    return await cart.get(db, user)
