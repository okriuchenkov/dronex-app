import uuid
from datetime import timedelta

from sqlalchemy import func, select

from app import clock, stock
from app.db import session_factory
from app.models import Order, OrderItem, Product, Shop, Stock, User, Variant
from app.seed import DEMO_EMAIL, seed_catalog


async def add_orders(n, *, start, step=timedelta(minutes=1), duration_s=60, shop="DXL", email=DEMO_EMAIL, tag="T"):
    """n paid orders; order i is paid at start + i*step and delivered duration_s later. Returns their ids."""
    async with session_factory() as s:
        user = (await s.scalars(select(User).where(User.email == email))).one()
        shop = (await s.scalars(select(Shop).where(Shop.name == shop))).one()
        os = [Order(user_id=user.id, shop_id=shop.id, tracking_number=f"{tag}{i:04d}", address="a", lng=0, lat=0,
                    amount=1, taxes=0, discount=0, route=[[0, 0], [1, 1]], duration_s=duration_s,
                    created_at=start + i * step, paid_at=start + i * step, payment_status="paid",
                    departs_at=start + i * step) for i in range(n)]  # as paid before M4: no hold, no events
        s.add_all(os)
        await s.commit()
        return [str(o.id) for o in os]


async def assert_never_oversold(db):
    """The stock invariant (M6b): on every shelf row the lines of holding orders take no more than its quantity."""
    held = (select(OrderItem.stock_id, func.sum(OrderItem.quantity).label("n")).join(Order, Order.id == OrderItem.order_id)
            .where(stock.holding(clock.now())).group_by(OrderItem.stock_id).subquery())
    over = (await db.execute(select(Stock.id, Stock.quantity, held.c.n).join(held, held.c.stock_id == Stock.id)
                             .where(held.c.n > Stock.quantity))).all()
    assert not over, f"oversold shelf rows (id, quantity, held): {over}"


async def shelf(shop="DXL", n=0, owner=None):
    """The id of the n-th shelf row of a shop (by product, then variant); owner: a guest's own shelves, else the shared ones."""
    async with session_factory() as s:
        q = (select(Stock.id).join(Shop, Shop.id == Stock.shop_id).join(Variant, Variant.id == Stock.variant_id)
             .join(Product, Product.id == Variant.product_id)
             .where(Shop.name == shop, Stock.user_id.is_not_distinct_from(owner)).order_by(Product.name, Variant.position))
        ids = list(await s.scalars(q))
        if not ids:  # a test that did not seed the catalog
            await seed_catalog(s)
            await s.commit()
            ids = list(await s.scalars(q))
        return str(ids[n])


async def fill_cart(client, shop="DXL", lines=((0, 1),)):
    """Put (shelf row number, quantity) lines of a shop in the user's cart (a demo guest's own shelves, else the shared
    ones); returns the shelf row ids."""
    email = (await client.get("/api/me")).json()["email"]
    async with session_factory() as s:
        owner = await s.scalar(select(Stock.user_id).join(User, User.id == Stock.user_id).where(User.email == email))
    ids = [await shelf(shop, n, owner) for n, _ in lines]
    for i, (_, q) in zip(ids, lines):
        r = await client.post("/api/cart/items", json={"stockId": i, "quantity": q, "replace": True})
        assert r.status_code == 200, r.text
    return ids


async def new_order(client, shop="DXL", lines=((0, 1),), address=None, key=None):
    """An order the only way there is: fill the cart and check it out. Returns the response (201, or what the API said)."""
    from test_orders import WORTH
    await fill_cart(client, shop, lines)
    return await client.post("/api/orders", json={"address": address or WORTH}, headers={"idempotency-key": key} if key else {})


async def delivery_only_order(amount=22, taxes=2.84, shop="DXL", email=DEMO_EMAIL):
    """An unpaid order from before M6b: no lines, no hold, "Amount:" in the payment sheet. The API cannot make one any
    more, so the row is inserted (as the seed does)."""
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == email))
        shop = await s.scalar(select(Shop).where(Shop.name == shop))
        o = Order(user_id=user.id, shop_id=shop.id, tracking_number=f"T{uuid.uuid4().hex[:10]}", address="a",
                  lng=0, lat=0, amount=amount, taxes=taxes, discount=0, route=[[0, 0], [1, 1]], duration_s=600)
        s.add(o)
        await s.commit()
        return str(o.id)
