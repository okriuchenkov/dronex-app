""""Try demo": a throwaway account per visitor with Julia's data, deleted a day later (app/cleanup.py)."""
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.auth import hash_password
from app.cleanup import old_demo_users
from app.models import Shop, User
from app.seed import PROFILE, fill_demo


async def purge_old(db: AsyncSession) -> int:
    """Delete demo users older than a day. Does not commit."""
    return (await db.execute(old_demo_users(clock.now()))).rowcount


async def create(db: AsyncSession) -> User:
    """A demo user with Julia's data; the shops must be seeded (`python -m app.seed --catalog`). Does not commit."""
    # .invalid never receives mail; the password is random and dropped: nobody can sign in with it or confirm changes
    password_hash = await hash_password(secrets.token_urlsafe(32))
    user = User(email=f"demo-{uuid.uuid4()}@demo.dronex.invalid", password_hash=password_hash, is_demo=True, **PROFILE)
    db.add(user)
    await db.flush()
    shops = {s.name: s for s in await db.scalars(select(Shop))}
    await fill_demo(db, user, shops, unique_tracking=True)
    return user
