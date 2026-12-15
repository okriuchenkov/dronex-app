from datetime import timedelta

from sqlalchemy import select

from app.db import session_factory
from app.models import Promo, Shop

from test_cards import CARD, register
from test_auth import post
from test_pay import NOW, promo_id, setup


async def test_requires_login(client):
    assert (await client.get("/api/promos")).status_code == 401


async def test_lists_promos_valid_today(client, clock):
    await setup(client, clock)
    today = NOW.date()
    async with session_factory() as s:
        shop = await s.scalar(select(Shop).where(Shop.name == "DXL"))
        s.add_all([Promo(shop_id=shop.id, title=t, discount_percent=10, valid_from=today + timedelta(days=a),
                         valid_to=today + timedelta(days=b), logo="/promos/dxl.svg")
                   for t, a, b in (("past", -9, -1), ("future", 1, 9), ("ends today", -9, 0), ("starts today", 0, 9))])
        await s.commit()
    promos = (await client.get("/api/promos")).json()
    assert {(p["shop"], p["title"]) for p in promos} == {
        ("DXL", "-5% on delivery"), ("Samsung Service Center", "-20% on delivery"),
        ("American Eagle", "-20% on delivery"), ("DXL", "ends today"), ("DXL", "starts today")}
    p = next(p for p in promos if p["shop"] == "Samsung Service Center")
    assert set(p) == {"id", "shop", "title", "discountPercent", "validFrom", "validTo", "logo", "used"}
    assert p["discountPercent"] == 20 and p["logo"] == "/promos/samsung.svg" and p["used"] is False
    assert p["validFrom"] == str(today - timedelta(days=1)) and p["validTo"] == str(today + timedelta(days=30))


async def test_used_is_per_user(client, clock):
    order_id, card = await setup(client, clock)
    promo = await promo_id()
    assert (await post(client, f"/api/orders/{order_id}/pay", {"cardId": card, "promoId": promo})).status_code == 200
    used = {p["id"]: p["used"] for p in (await client.get("/api/promos")).json()}
    assert used[promo] is True and sum(used.values()) == 1

    await register(client, "stranger@gmail.com")
    assert (await post(client, "/api/cards", CARD)).status_code == 201
    assert not any(p["used"] for p in (await client.get("/api/promos")).json())
