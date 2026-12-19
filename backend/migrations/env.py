import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base, parse_db_url
from app.settings import settings

target_metadata = Base.metadata


def ours(name, type_, parent_names):
    """Autogenerate must not drop the LangGraph checkpointer's own tables (app/assistant_actions.py creates them)."""
    return not (type_ == "table" and name.startswith("checkpoint"))


def run(conn):
    context.configure(connection=conn, target_metadata=target_metadata, include_name=ours)
    with context.begin_transaction():
        context.run_migrations()


async def main():
    engine = create_async_engine(parse_db_url(settings.database_url))
    async with engine.connect() as conn:
        await conn.run_sync(run)
    await engine.dispose()


asyncio.run(main())
