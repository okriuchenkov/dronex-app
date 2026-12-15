from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.settings import settings

# ponytail: NullPool — one connection per request; switch to a pool when load matters.
# hide_parameters: e-mails and password hashes stay out of DB error texts, hence out of logs.
engine = create_async_engine(settings.database_url, poolclass=NullPool, hide_parameters=True)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory() as s:
        yield s


SessionDep = Annotated[AsyncSession, Depends(get_session)]
