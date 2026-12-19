from datetime import timedelta

from sqlalchemy import func, select

from app import clock, stock
from app.db import session_factory
from app.models import Order, OrderItem, Shop, Stock, User
from app.seed import DEMO_EMAIL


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
