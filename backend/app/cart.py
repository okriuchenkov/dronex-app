"""The cart (M6b): lines of one shop on the user's own shelves (stock.shelf_owner). It holds nothing: checkout takes
the goods. Every change takes `lock` first and commits at the end; `add` is the one function the product screen and
the assistant both call."""
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, stock
from app.errors import ApiError
from app.models import CartItem, Product, Shop, Stock, User, Variant
from app.catalog import ShopRef
from app.schemas import Api

MAX_QUANTITY = 10
MAX_LINES = 20


class CartLine(Api):
    id: str
    stock_id: str
    product_id: str
    product: str
    variant: str
    image: str
    unit_price: float  # today's shelf price; the order keeps the one of its checkout
    quantity: int
    available: int


class CartOut(Api):
    shop: ShopRef | None  # null for an empty cart
    lines: list[CartLine]
    goods_total: float
    fits: bool  # false when a line wants more than is available: checkout is off


def fingerprint(c: CartOut) -> list[list]:
    """What a replace card promised to drop: the (stock id, quantity) lines, sorted."""
    return sorted([ln.stock_id, ln.quantity] for ln in c.lines)


async def lock(db: AsyncSession, user: User) -> None:
    """The cart lock: the user's row FOR NO KEY UPDATE (key_share without read). Inserts referencing users take
    FOR KEY SHARE, which it does not block."""
    await db.execute(select(User.id).where(User.id == user.id).with_for_update(key_share=True))


async def get(db: AsyncSession, user: User) -> CartOut:
    rows = (await db.execute(
        select(CartItem, Stock, Variant, Product, Shop).join(Stock, Stock.id == CartItem.stock_id)
        .join(Variant, Variant.id == Stock.variant_id).join(Product, Product.id == Variant.product_id)
        .join(Shop, Shop.id == Stock.shop_id).where(CartItem.user_id == user.id)
        .order_by(Product.name, Variant.position))).all()
    left = await stock.available(db, [s.id for _, s, *_ in rows], clock.now())
    lines = [CartLine(id=str(i.id), stock_id=str(s.id), product_id=str(p.id), product=p.name, variant=v.label,
                      image=p.image, unit_price=s.price, quantity=i.quantity, available=left[s.id])
             for i, s, v, p, _ in rows]
    shop = rows[0][4] if rows else None
    return CartOut(shop=shop and ShopRef.of(shop), lines=lines,
                   goods_total=float(sum(s.price * i.quantity for i, s, *_ in rows)),
                   fits=all(ln.quantity <= ln.available for ln in lines))


async def add(db: AsyncSession, user: User, stock_id: uuid.UUID, quantity: int, replace: bool = False) -> CartOut:
    """Add a quantity of a shelf row; the same row adds up. Another shop's cart: 409 cart_other_shop, unless
    `replace`, which empties it first. Never checks or holds stock: the cart shows what is left."""
    await lock(db, user)
    row = await db.scalar(select(Stock).where(
        Stock.id == stock_id, Stock.user_id.is_not_distinct_from(stock.shelf_owner(user))))
    if not row:
        raise ApiError(404, "Product not found")  # someone else's shelf looks exactly like a missing one
    items = (await db.execute(select(CartItem, Shop).join(Stock, Stock.id == CartItem.stock_id)
                              .join(Shop, Shop.id == Stock.shop_id).where(CartItem.user_id == user.id))).all()
    other = next((shop for _, shop in items if shop.id != row.shop_id), None)
    if other and not replace:
        raise ApiError(409, f"Your cart has items from {other.name}", code="cart_other_shop",
                       extra={"shop": ShopRef.of(other).model_dump()})
    if other:
        await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
        items = []
    line = next((i for i, _ in items if i.stock_id == row.id), None)
    total = quantity + (line.quantity if line else 0)
    if not 1 <= quantity or total > MAX_QUANTITY:
        raise ApiError(422, f"A line holds 1 to {MAX_QUANTITY} items", "quantity")
    if line:
        line.quantity = total
    elif len(items) >= MAX_LINES:
        raise ApiError(422, f"A cart holds up to {MAX_LINES} lines", "stockId")
    else:
        db.add(CartItem(user_id=user.id, stock_id=row.id, quantity=quantity))
    await db.commit()
    return await get(db, user)


async def own_line(db: AsyncSession, user: User, line_id: uuid.UUID) -> CartItem:
    line = await db.scalar(select(CartItem).where(CartItem.id == line_id, CartItem.user_id == user.id))
    if not line:
        raise ApiError(404, "Cart line not found")  # another user's line looks exactly like a missing one
    return line
