"""#360: deleting an old demo account must not depend on which users FK cascade PostgreSQL fires first.
The FK triggers run in name order (RI_ConstraintTrigger_a_<oid>, compared as text); a fresh database fires the
orders cascade before the stock one. These tests re-create orders_user_id_fkey so stock's cascade fires first,
as a production database could after an OID counter crosses a power of ten, and put the order back afterwards."""
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app import cleanup
from app.db import engine, session_factory
from app.models import Order, OrderItem, Stock, User
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: the autouse fixture seeding the shops)

RECREATE = ("ALTER TABLE {t} DROP CONSTRAINT {t}_user_id_fkey, ADD CONSTRAINT {t}_user_id_fkey"
            " FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE")
FIRING = ("SELECT c.conname, t.tgname FROM pg_trigger t JOIN pg_constraint c ON c.oid = t.tgconstraint"
          " WHERE c.conname IN ('orders_user_id_fkey', 'stock_user_id_fkey')"
          " AND t.tgname LIKE 'RI_ConstraintTrigger_a_%' AND t.tgtype & 8 = 8 ORDER BY t.tgname COLLATE \"C\"")  # 8: ON DELETE


async def recreate(*tables):
    """Re-create the users FKs in this order (one transaction), so the last one's trigger is the newest; returns the
    FKs in the order PostgreSQL fires them (trigger name as text). Re-created together, their oids are a few apart."""
    async with engine.begin() as c:
        for t in tables:
            await c.exec_driver_sql(RECREATE.format(t=t))
        rows = (await c.exec_driver_sql(FIRING)).all()
    # across a power of ten text order is not oid order: the test would then check another order than it claims
    assert len({len(name) for _, name in rows}) == 1, f"trigger oids differ in digit count, rerun the test: {rows}"
    return [con for con, _ in rows]


@pytest.fixture
async def stock_cascade_first():
    assert await recreate("stock", "orders") == ["stock_user_id_fkey", "orders_user_id_fkey"]
    yield
    assert await recreate("orders", "stock") == ["orders_user_id_fkey", "stock_user_id_fkey"]  # as a fresh database


async def old_demo_with_lines(client, clock):
    clock.set(datetime.now(UTC))
    body = await demo(client)
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == body["email"]))
        assert await s.scalar(select(func.count()).select_from(OrderItem).join(Order).where(Order.user_id == uid))
    clock.advance(24 * 3600 + 1)
    return uid


async def assert_gone(uid):
    async with session_factory() as s:
        for model in (User, Order, Stock):
            key = model.id if model is User else model.user_id
            assert await s.scalar(select(func.count()).select_from(model).where(key == uid)) == 0, model


async def test_startup_cleanup_deletes_an_old_demo_with_order_lines(client, clock, stock_cascade_first):
    uid = await old_demo_with_lines(client, clock)
    assert (await cleanup.run())["demo_users"] == 1
    await assert_gone(uid)


async def test_try_demo_purges_an_old_demo_with_order_lines(client, clock, stock_cascade_first):
    uid = await old_demo_with_lines(client, clock)
    async with from_ip("10.0.0.9") as c:
        await demo(c)  # 201: purge_old ran in the request
    await assert_gone(uid)
