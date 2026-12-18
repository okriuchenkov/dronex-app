"""Idempotent seed: `python -m app.seed`. Shops and promos are upserted; the demo user is recreated.
`python -m app.seed --catalog`: shops and promos only (production)."""
import asyncio
import re
import secrets
import string
import sys
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, fleet, flight, payments
from app.auth import hasher
from app.db import session_factory, engine
from app.models import Card, Drone, Order, Payment, Promo, Shop, User
from app.geo import build_route, distance_km, flight_seconds
from app.seed_data import ADDRESS, CARDS, ORDERS, PAST_SHOPS, PROMOS, SHOPS
from app.settings import settings

DEMO_EMAIL = "julia_mayer@gmail.com"
FLIGHT_S = 3 * 3600


# Julia's profile: the seeded account and every "Try demo" account (app/demo.py) look the same
PROFILE = {"name": "Julia Mayer", "city": "New York City", "avatar_url": "/avatar.png"}


def drones(n: int, user_id=None) -> list[Drone]:
    return [Drone(code=f"DX-{i:02}", user_id=user_id) for i in range(1, n + 1)]


async def seed_catalog(s: AsyncSession) -> dict[str, Shop]:
    """Shops and promos, upserted by name; other shops stay. The shared fleet: missing drones are added, none deleted
    (orders keep theirs). Returns the shops by name."""
    now = clock.now()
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
    have = set(await s.scalars(select(Drone.code).where(Drone.user_id.is_(None))))
    s.add_all(d for d in drones(settings.fleet_size) if d.code not in have)
    return shops


async def seed(password: str | None = None) -> None:
    password = password or settings.demo_password
    if not password:
        raise SystemExit("DEMO_PASSWORD is empty: set it in backend/.env")
    async with session_factory() as s, s.begin():
        shops = await seed_catalog(s)
        await s.execute(delete(User).where(User.email == DEMO_EMAIL))  # FKs cascade to orders, cards, sessions
        user = User(email=DEMO_EMAIL, password_hash=hasher.hash(password), **PROFILE)
        s.add(user)
        await s.flush()
        await fill_demo(s, user, shops, unique_tracking=False)


async def fill_demo(s: AsyncSession, user: User, shops: dict[str, Shop], *, unique_tracking: bool) -> None:
    """Julia's cards, orders (1 awaiting payment, 2 in flight, the rest delivered) and notice marks for `user`.
    unique_tracking: fresh random digits in each tracking number (same letters and length), for many demo users."""
    now = clock.now()
    # random digits: collisions are retried by app/demo.py
    track_no = (lambda t: re.sub(r"\d", lambda _: secrets.choice(string.digits), t)) if unique_tracking else str
    for brand, last4, exp, default in CARDS:
        s.add(Card(user_id=user.id, brand=brand, last4=last4, holder=user.name, exp=exp, is_default=default))

    if user.is_demo:  # its own fleet: the two parcels in the air take DX-01 and DX-02, DX-03 is free
        s.add_all(drones(3, user.id))
    label, lng, lat = ADDRESS
    specs = []  # (tracking, shop, amount, taxes, created_at, paid_at, duration_s)
    for i, (track, shop, amount, taxes) in enumerate(ORDERS):
        if i == 0:  # awaiting payment: its route's real flight, as a new order gets (3 h would hold a drone for 3 h)
            sh = shops[shop]
            dur = flight_seconds(distance_km((sh.lng, sh.lat), (lng, lat)), settings.flight_scale)
            created, paid = now - timedelta(minutes=30), None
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
    ends = []
    for i, (track, shop, amount, taxes, created, paid, dur) in enumerate(specs):
        sh = shops[shop]
        o = Order(id=uuid.uuid4(), user_id=user.id, shop_id=sh.id, tracking_number=track_no(track), address=label,
                  lng=lng, lat=lat, amount=amount, taxes=taxes, discount=0,
                  route=build_route((sh.lng, sh.lat), (lng, lat)), duration_s=dur, created_at=created)
        s.add(o)
        if paid:  # paid back then: the flight plan as a real payment writes it (the id seeds its events)
            if user.is_demo and i < 3:  # in the air; Julia's seeded orders take no drone of the shared fleet
                await fleet.launch(s, o, paid)
            else:
                flight.start(o, paid)
            if i == 1 and unique_tracking:  # the assistant's demo: the first parcel in the air already met a headwind
                o.events, o.delay_s = [{"at": 0.01, "kind": "wind", "delayS": 90}], 90  # 1% of 3 h: 108 s in
            ends.append(o.departs_at + timedelta(seconds=o.duration_s + o.delay_s))
            s.add(Payment(order_id=o.id, user_id=user.id, provider="demo_seed", kind="payment", status="success",
                          amount_usd=payments.total_usd(o), created_at=paid))

    # exactly the newest delivery is unread: read-mark sits between the two latest deliveries
    done = sorted(e for e in ends if e <= now)
    # the notices screen shows the 3 newest (cleared-mark between the 3rd and 4th)
    user.notices_cleared_at = done[-4] + (done[-3] - done[-4]) / 2
    user.notices_read_at = done[-2] + (done[-1] - done[-2]) / 2


async def main(args: list[str]) -> None:
    if args not in ([], ["--catalog"]):
        raise SystemExit("usage: python -m app.seed [--catalog]")
    if args:  # production: shops and promos only, no Julia
        async with session_factory() as s, s.begin():
            await seed_catalog(s)
    else:
        await seed()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
