from datetime import timedelta

from sqlalchemy import select

from app.db import session_factory
from app.models import Order, Shop, User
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
