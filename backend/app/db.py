import os
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.settings import settings


def parse_db_url(raw: str) -> URL:
    # SQLAlchemy's parse errors quote the URL, password included; keep them (and their chain) out of logs.
    try:
        return make_url(raw)
    except Exception:
        raise RuntimeError("DATABASE_URL is not a valid database URL") from None


# ponytail: a pool of 5 plus 10 overflow = at most 15 connections per process (Neon's limit is the ceiling). NullPool hit
# PostgreSQL's connection limit at 100 users (docs/perf/README.md). pool_pre_ping + pool_recycle=240: Neon suspends
# compute after ~5 min idle and drops connections, so a connection is replaced when dead or older than 4 minutes.
# pool_timeout=5: with all 15 taken (a chat turn holds one for its whole reply) the next request gets a 503 after 5 s.
# hide_parameters: e-mails and password hashes stay out of DB error texts, hence out of logs.
POOL = {"pool_size": 5, "max_overflow": 10, "pool_pre_ping": True, "pool_recycle": 240, "pool_timeout": 5}
# DB_NULLPOOL: only the backend tests set it (tests/conftest.py).
engine = create_async_engine(parse_db_url(settings.database_url), hide_parameters=True,
                             **({"poolclass": NullPool} if os.environ.get("DB_NULLPOOL") else POOL))
session_factory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory() as s:
        yield s


SessionDep = Annotated[AsyncSession, Depends(get_session)]
