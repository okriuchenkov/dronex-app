from datetime import timedelta

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app import clock
from app.db import session_factory
from app.models import Card, Order, Product, Promo, Shop, Stock, User, Variant
from app.seed import DEMO_EMAIL, main, seed


async def test_seed_is_idempotent_and_keeps_foreign_data():
    async with session_factory() as s:
        other = User(name="Bob", email="bob@x.io", password_hash="x", city="NYC", avatar_url="")
        s.add(other)
        await s.flush()
        shop = Shop(name="Other Shop", category="food", address="a", lng=-74.0, lat=40.71)
        s.add(shop)
        await s.flush()
        s.add(Order(user_id=other.id, shop_id=shop.id, tracking_number="BOB1", address="a", lng=-74.0, lat=40.71,
                    amount=1, taxes=0, discount=0, route=[], duration_s=60, created_at=clock.now()))
        await s.commit()

    await seed("demo-pass-1")
    await seed("demo-pass-1")

    async with session_factory() as s:
        count = lambda m: s.scalar(select(func.count()).select_from(m))  # noqa: E731
        demo = (await s.scalars(select(User).where(User.email == DEMO_EMAIL))).one()
        assert await count(Shop) == 9  # 8 partners + Other Shop
        assert await count(Promo) == 3
        assert await count(User) == 2
        assert await count(Card) == 2
        orders = (await s.scalars(select(Order).where(Order.user_id == demo.id))).all()
        now = clock.now()
        assert sum(o.paid_at is None for o in orders) == 1
        assert sum(bool(o.paid_at) and o.paid_at + timedelta(seconds=o.duration_s) > now for o in orders) == 2
        assert sum(bool(o.paid_at) and o.paid_at + timedelta(seconds=o.duration_s) <= now for o in orders) >= 15
        assert await s.scalar(select(func.count()).select_from(Order).where(Order.tracking_number == "BOB1")) == 1


async def test_shop_with_orders_cannot_be_deleted():
    await seed("demo-pass-1")
    async with session_factory() as s:
        shop_id = (await s.scalars(select(Order.shop_id))).first()
        with pytest.raises(IntegrityError):
            await s.execute(delete(Shop).where(Shop.id == shop_id))
        await s.rollback()
        assert await s.scalar(select(func.count()).select_from(Order).where(Order.shop_id == shop_id)) > 0


async def test_catalog_only():  # python -m app.seed --catalog
    await main(["--catalog"])
    async with session_factory() as s:
        count = lambda m: s.scalar(select(func.count()).select_from(m))  # noqa: E731
        assert (await count(Shop), await count(Promo), await count(User), await count(Order)) == (8, 3, 0, 0)
        # the catalog comes with it: 42 products, every shelf row shared (no owner)
        assert (await count(Product), await count(Variant), await count(Stock)) == (42, 100, 138)
        assert await s.scalar(select(func.count()).select_from(Stock).where(Stock.user_id.is_not(None))) == 0


async def test_unknown_argument_seeds_nothing():
    with pytest.raises(SystemExit, match="usage"):
        await main(["--catalgo"])
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Shop)) == 0
