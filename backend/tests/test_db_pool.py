"""The pool of app/db.py (the other tests run on NullPool, see conftest) survives a connection that the database dropped:
Neon does this when it suspends compute."""
import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import POOL, engine


async def test_next_request_survives_a_killed_connection():
    pooled = create_async_engine(engine.url, **POOL)  # built as app/db.py's engine is
    try:
        async with pooled.connect() as c:
            pid = (await c.execute(text("select pg_backend_pid()"))).scalar_one()
        assert pooled.pool.checkedin() == 1  # the connection waits in the pool
        admin = await asyncpg.connect(engine.url.set(drivername="postgresql").render_as_string(hide_password=False))
        try:
            await admin.execute("select pg_terminate_backend($1)", pid)
        finally:
            await admin.close()
        async with pooled.connect() as c:  # pool_pre_ping notices the dead connection and opens a new one
            assert (await c.execute(text("select pg_backend_pid()"))).scalar_one() != pid
    finally:
        await pooled.dispose()
