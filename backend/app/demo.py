""""Try demo": a throwaway account per visitor with Julia's data, deleted a day later (app/cleanup.py)."""
import secrets
import uuid

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.auth import hash_password
from app.cleanup import old_demo_users
from app.errors import ApiError
from app.models import Shop, Stock, User
from app.seed import PROFILE, fill_demo, shelf_rows
from app.seed_data import SHOPS


async def catalog(db: AsyncSession) -> dict[str, Shop]:
    """The seeded shops (`python -m app.seed --catalog`); 503 if they are missing."""
    shops = {s.name: s for s in await db.scalars(select(Shop))}
    if not set(SHOPS) <= shops.keys():
        raise ApiError(503, "Demo is not available")
    return shops


async def purge_old(db: AsyncSession) -> int:
    """Delete demo users older than a day, skipping any in use (cleanup.old_demo_users). Does not commit."""
    return await old_demo_users(db, clock.now())


async def create(db: AsyncSession, shops: dict[str, Shop]) -> User:
    """A demo user with Julia's data. Does not commit."""
    # .invalid never receives mail; the password is random and dropped: nobody can sign in with it or confirm changes
    password_hash = await hash_password(secrets.token_urlsafe(32))
    # ponytail: random tracking numbers + retry. At the 300/day cap ~5400 live HS<9 digits>US numbers, so a demo
    # collides with ~1e-4 chance; 3 tries make a failed request ~1e-12. A sequence-based number if the cap grows a lot.
    for attempt in range(3):
        try:
            async with db.begin_nested():  # a collision rolls back only this try, the purge stays
                user = User(email=f"demo-{uuid.uuid4()}@demo.dronex.invalid", password_hash=password_hash,
                            is_demo=True, **PROFILE)
                db.add(user)
                await db.flush()
                await db.execute(insert(Stock), [{**r, "user_id": user.id} for r in await shelf_rows(db, shops)])
                await fill_demo(db, user, shops, unique_tracking=True)
                await db.flush()
            return user
        except IntegrityError:
            if attempt == 2:
                raise
