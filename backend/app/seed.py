"""Idempotent seed: `python -m app.seed`. Shops and promos are upserted; the demo user is recreated."""
import asyncio
from datetime import timedelta

from sqlalchemy import delete, select

from app import clock
from app.auth import hasher
from app.db import session_factory, engine
from app.models import Card, Order, Promo, Shop, User
from app.geo import build_route
from app.seed_data import ADDRESS, CARDS, ORDERS, PAST_SHOPS, PROMOS, SHOPS
from app.settings import settings

DEMO_EMAIL = "julia_mayer@gmail.com"
FLIGHT_S = 3 * 3600


async def seed(password: str | None = None) -> None:
    password = password or settings.demo_password
    if not password:
        raise SystemExit("DEMO_PASSWORD is empty: set it in backend/.env")
    now = clock.now()
    async with session_factory() as s, s.begin():
        shops = {}
        for name, (category, address, lng, lat) in SHOPS.items():
            shop = await s.scalar(select(Shop).where(Shop.name == name)) or Shop(name=name)
            shop.category, shop.address, shop.lng, shop.lat = category, address, lng, lat
            s.add(shop)
            shops[name] = shop
        await s.flush()
        for name, title, percent, logo in PROMOS:
            promo = await s.scalar(select(Promo).where(Promo.shop_id == shops[name].id, Promo.title == title)) \
                or Promo(shop_id=shops[name].id, title=title)
            promo.discount_percent, promo.logo = percent, logo
            promo.valid_from, promo.valid_to = (now - timedelta(days=1)).date(), (now + timedelta(days=30)).date()
            s.add(promo)

        await s.execute(delete(User).where(User.email == DEMO_EMAIL))  # FKs cascade to orders, cards, sessions
        user = User(name="Julia Mayer", email=DEMO_EMAIL, password_hash=hasher.hash(password),
                    city="New York City", avatar_url="/avatar.png")
        s.add(user)
        await s.flush()
        for brand, last4, exp, default in CARDS:
            s.add(Card(user_id=user.id, brand=brand, last4=last4, holder=user.name, exp=exp, is_default=default))

        label, lng, lat = ADDRESS
        specs = []  # (tracking, shop, amount, taxes, created_at, paid_at, duration_s)
        for i, (track, shop, amount, taxes) in enumerate(ORDERS):
            if i == 0:
                created, paid, dur = now - timedelta(minutes=30), None, FLIGHT_S
            elif i < 3:
                created, paid, dur = now - timedelta(minutes=20), now - timedelta(minutes=5), FLIGHT_S
            else:  # delivered 1-3 days ago after a 50 min flight
                paid = now - timedelta(days=i - 2, hours=3)
                created, dur = paid - timedelta(minutes=5), 3000
            specs.append((track, shop, amount, taxes, created, paid, dur))
        for i in range(18):  # history: 18 deliveries 7..~84 days ago
            paid = now - timedelta(days=7 + i * 4 + (i % 3), hours=2 + i % 8)
            specs.append((f"HS{100200300 + i * 7919}US", PAST_SHOPS[i % len(PAST_SHOPS)], 10 + i, 1.2,
                          paid - timedelta(minutes=5), paid, 3000))
        for track, shop, amount, taxes, created, paid, dur in specs:
            sh = shops[shop]
            s.add(Order(user_id=user.id, shop_id=sh.id, tracking_number=track, address=label, lng=lng, lat=lat,
                        amount=amount, taxes=taxes, discount=0, route=build_route((sh.lng, sh.lat), (lng, lat)),
                        duration_s=dur, created_at=created, paid_at=paid))

        # exactly the newest delivery is unread: read-mark sits between the two latest deliveries
        done = sorted(p + timedelta(seconds=d) for *_, p, d in specs if p and p + timedelta(seconds=d) <= now)
        # the notices screen shows the 3 newest (cleared-mark between the 3rd and 4th)
        user.notices_cleared_at = done[-4] + (done[-3] - done[-4]) / 2
        user.notices_read_at = done[-2] + (done[-1] - done[-2]) / 2


async def main() -> None:
    await seed()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
