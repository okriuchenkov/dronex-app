import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import Base
from app.settings import settings

target_metadata = Base.metadata


def run(conn):
    context.configure(connection=conn, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def main():
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        await conn.run_sync(run)
    await engine.dispose()


asyncio.run(main())
