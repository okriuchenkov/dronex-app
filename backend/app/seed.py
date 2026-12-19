"""Idempotent seed: `python -m app.seed`. Shops and promos are upserted; the demo user is recreated.
`python -m app.seed --catalog`: shops and promos only (production)."""
import asyncio
import re
import secrets
import string
import sys
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import delete, func, literal_column, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, fleet, flight, payments, stock
from app.auth import hasher
from app.db import session_factory, engine
from app.models import Card, Drone, Order, OrderItem, Payment, Product, Promo, Shop, Stock, User, Variant
from app.geo import build_route, distance_km, flight_seconds
from app.seed_data import ADDRESS, CARDS, ORDERS, PAST_SHOPS, PROMOS, SHOPS, SHOWCASE, catalog, image, label, shelves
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
    await s.flush()
    await seed_products(s, shops)
    return shops


def _key(values: dict) -> tuple:
    return tuple(sorted(values.items()))


async def seed_products(s: AsyncSession, shops: dict[str, Shop]) -> None:
    """Products and variants by name and values; then the shared shelves: missing rows are added, prices updated, and
    a quantity topped up to its base level plus what holding orders take. It never goes down. Nothing is deleted."""
    products = {p.name: p for p in await s.scalars(select(Product))}
    for name, category, description, options, _ in catalog():
        p = products.setdefault(name, Product(name=name))
        p.category, p.description, p.image, p.options = category, description, image(name), list(options)
        s.add(p)
    await s.flush()
    have = {(v.product_id, _key(v.values)): v for v in await s.scalars(select(Variant))}
    for name, _, _, _, variants in catalog():
        for i, (values, _) in enumerate(variants):
            v = have.get((products[name].id, _key(values))) or Variant(product_id=products[name].id, values=values)
            v.label, v.position = label(values), i
            s.add(v)
    await s.flush()
    rows = await shelf_rows(s, shops)
    # the upsert locks rows in VALUES order; take them in id order first, like checkout (stock.lock), or the two deadlock.
    # FOR NO KEY UPDATE: what the upsert takes anyway; cart_items' FOR KEY SHARE on the FK is not blocked
    await s.execute(select(Stock.id).where(Stock.user_id.is_(None), tuple_(Stock.shop_id, Stock.variant_id).in_(
        [(r["shop_id"], r["variant_id"]) for r in rows])).order_by(Stock.id).with_for_update(key_share=True))
    ins = insert(Stock).values([{**r, "user_id": None} for r in rows])
    held = (select(func.coalesce(func.sum(OrderItem.quantity), 0)).select_from(OrderItem)
            .join(Order, Order.id == OrderItem.order_id).where(OrderItem.stock_id == literal_column("stock.id"), stock.holding(clock.now()))
            .scalar_subquery())  # stock.id: the row ON CONFLICT hit; the ORM would add `stock` to the FROM
    await s.execute(ins.on_conflict_do_update(
        constraint="stock_shop_id_variant_id_user_id_key",
        set_={"price": ins.excluded.price, "quantity": func.greatest(Stock.quantity, ins.excluded.quantity + held)}))


async def shelf_rows(s: AsyncSession, shops: dict[str, Shop]) -> list[dict]:
    """The seed's shelf rows at base quantities, without an owner: [{shop_id, variant_id, price, quantity}]."""
    ids = {(n, _key(v)): i for i, n, v in await s.execute(
        select(Variant.id, Product.name, Variant.values).join(Product, Product.id == Variant.product_id))}
    return [{"shop_id": shops[shop].id, "variant_id": ids[name, _key(values)], "price": price, "quantity": qty}
            for shop, name, values, price, qty in shelves()]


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
    """Julia's cards, orders (1 awaiting payment, 2 in flight, the rest delivered; each with 1-3 lines of goods) and
    notice marks for `user`.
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
    # goods from the user's shelves (a guest's own, Julia's the shared ones), as checkout snapshots them. Showcase rows
    # stay as they are; seed() runs inside seed_catalog's transaction, which locked the shared rows and topped them up
    # by what Julia's old orders hold, so her new lines always fit.
    shelf = {}
    for row, name, variant, shop_name in await s.execute(
            select(Stock, Product.name, Variant.label, Shop.name).join(Variant, Variant.id == Stock.variant_id)
            .join(Product, Product.id == Variant.product_id).join(Shop, Shop.id == Stock.shop_id)
            .where(Stock.user_id.is_not_distinct_from(stock.shelf_owner(user))).order_by(Product.name, Variant.position)):
        if (shop_name, name, variant) not in SHOWCASE:
            shelf.setdefault(row.shop_id, []).append((row, name, variant))
    ends = []
    for i, (track, shop, amount, taxes, created, paid, dur) in enumerate(specs):
        sh = shops[shop]
        rows = shelf[sh.id]
        items = [OrderItem(stock_id=r.id, quantity=1 + (i + j) % 2, product=name, variant=variant, unit_price=r.price)
                 for j, (r, name, variant) in enumerate(rows[(i * 3 + j) % len(rows)] for j in range(1 + i % 3))]
        o = Order(id=uuid.uuid4(), user_id=user.id, shop_id=sh.id, tracking_number=track_no(track), address=label,
                  lng=lng, lat=lat, amount=Decimal(str(amount)), taxes=Decimal(str(taxes)), discount=0,
                  route=build_route((sh.lng, sh.lat), (lng, lat)), duration_s=dur, created_at=created, items=items,
                  goods_total=sum(it.unit_price * it.quantity for it in items), held_until=created + stock.HOLD)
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
