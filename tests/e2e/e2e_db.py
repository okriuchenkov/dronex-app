"""The e2e database dronex_e2e_<h> (h = md5 of the checkout path, as backend/tests/conftest.py).

Run from backend/ (`uv run --directory backend python ../tests/e2e/e2e_db.py url|setup`):
  url   — print its DATABASE_URL for the API process (base URL from the backend settings, only the name swapped);
  setup — drop and create it, `alembic upgrade head`, seed the demo (DEMO_PASSWORD from the environment);
  event <order-id> <at> <wind|hold> <delay-s> — give the order one flight event (the generator draws none at a tiny FLIGHT_SCALE);
  plan <order-id> <departs-in-s> <flight-s> — set the paid order's takeoff (from now, may be negative) and flight time, no events
    (a breakdown can only move an order when the fleet's busy times are minutes apart, but flights here last under a second);
  hold <order-id> <seconds-left> — set the unpaid order's hold to end that long from now (negative: it ended);
  restock <stock-id> <n> [<stock-id> <n> ...] — put n more on shared shelf rows (a test that takes n from a row adds them first, so
    parallel tests never starve each other; a demo's own row is left alone);
  bare <email> — give that user an unpaid order without lines, as the orders from before M6b (the API cannot make one any more);
    prints {"id", "trackingNumber"};
  drop  — drop it (global teardown, so bases of removed worktrees do not pile up).
"""
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import asyncpg
from sqlalchemy.engine import make_url

BACKEND = Path.cwd().resolve()
sys.path.insert(0, str(BACKEND))
from app.settings import settings  # noqa: E402  (reads backend/.env via app/envfile.py, or DATABASE_URL)

PREFIX = os.environ.get("E2E_DB_PREFIX", "dronex_e2e")  # "dronex_demo": the demo video's own base (playwright.demo.config.ts)
NAME = f"{PREFIX}_{hashlib.md5(str(BACKEND.parent).encode()).hexdigest()[:8]}"
assert re.fullmatch(r"dronex_(e2e|demo)_[0-9a-f]{8}", NAME)  # never drop anything but an e2e or demo base
base = make_url(settings.database_url)
url = base.set(database=NAME).render_as_string(hide_password=False)


async def admin(*sql: str) -> None:
    c = await asyncpg.connect(base.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False))
    for q in sql:
        await c.execute(q)
    await c.close()


DROP = f'DROP DATABASE IF EXISTS "{NAME}" WITH (FORCE)'


if sys.argv[1:] == ["url"]:
    print(url)
elif sys.argv[1:] == ["setup"]:
    asyncio.run(admin(DROP, f'CREATE DATABASE "{NAME}"'))
    env = {**os.environ, "DATABASE_URL": url}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
    subprocess.run([sys.executable, "-m", "app.seed"], cwd=BACKEND, env=env, check=True)
elif sys.argv[1:2] == ["event"] and len(sys.argv) == 6:
    _, oid, at, kind, delay = sys.argv[1:]
    ev = json.dumps([{"at": float(at), "kind": kind, "delayS": int(delay)}])
    assert kind in ("wind", "hold")

    async def put() -> None:
        c = await asyncpg.connect(base.set(drivername="postgresql", database=NAME).render_as_string(hide_password=False))
        await c.execute("UPDATE orders SET events = $1::jsonb, delay_s = $2 WHERE id = $3::uuid", ev, int(delay), oid)
        await c.close()

    asyncio.run(put())
elif sys.argv[1:2] == ["plan"] and len(sys.argv) == 5:
    _, oid, departs, flight = sys.argv[1:]

    async def plan() -> None:
        c = await asyncpg.connect(base.set(drivername="postgresql", database=NAME).render_as_string(hide_password=False))
        await c.execute("UPDATE orders SET departs_at = now() + $1 * interval '1 second', duration_s = $2, delay_s = 0, events = '[]'::jsonb"
                        " WHERE id = $3::uuid", float(departs), int(flight), oid)
        await c.close()

    asyncio.run(plan())
elif sys.argv[1:2] == ["hold"] and len(sys.argv) == 4:
    _, oid, left = sys.argv[1:]

    async def hold() -> None:
        c = await asyncpg.connect(base.set(drivername="postgresql", database=NAME).render_as_string(hide_password=False))
        await c.execute("UPDATE orders SET held_until = now() + $1 * interval '1 second' WHERE id = $2::uuid", float(left), oid)
        await c.close()

    asyncio.run(hold())
elif sys.argv[1:2] == ["restock"] and len(sys.argv) > 3 and len(sys.argv) % 2 == 0:
    pairs = list(zip(sys.argv[2::2], sys.argv[3::2]))

    async def restock() -> None:
        c = await asyncpg.connect(base.set(drivername="postgresql", database=NAME).render_as_string(hide_password=False))
        for sid, n in pairs:
            await c.execute("UPDATE stock SET quantity = quantity + $1 WHERE id = $2::uuid AND user_id IS NULL", int(n), sid)
        await c.close()

    asyncio.run(restock())
elif sys.argv[1:2] == ["bare"] and len(sys.argv) == 3:
    async def bare() -> None:
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

        from app.models import Order, Shop, User

        engine = create_async_engine(url)
        async with AsyncSession(engine) as s:
            user = (await s.scalars(select(User).where(User.email == sys.argv[2]))).one()
            shop = (await s.scalars(select(Shop).where(Shop.name == "American Eagle"))).one()
            o = Order(user_id=user.id, shop_id=shop.id, tracking_number=f"DX{uuid.uuid4().int % 10**9:09d}BA", amount=22, taxes=2.84,
                      discount=0, address="34 Worth St, New York", lng=-74.0066, lat=40.7178, route=[[-74.0094, 40.7095], [-74.0066, 40.7178]],
                      duration_s=600)
            s.add(o)
            await s.flush()
            print(json.dumps({"id": str(o.id), "trackingNumber": o.tracking_number}))
            await s.commit()
        await engine.dispose()

    asyncio.run(bare())
elif sys.argv[1:] == ["drop"]:
    asyncio.run(admin(DROP))
else:
    sys.exit(__doc__)
