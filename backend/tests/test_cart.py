"""M6b cart: one shop's lines on the user's own shelves, changed only by its owner, holding nothing."""
import asyncio
import uuid

import pytest
from sqlalchemy import func, select, update

from app.db import session_factory
from app.models import CartItem, Order, OrderItem, Product, Shop, Stock, User, Variant
from app.seed import seed_catalog
from helpers import assert_never_oversold
from test_auth import PASSWORD, register
from test_demo import demo, from_ip
from test_orders import WORTH


@pytest.fixture(autouse=True)
async def seeded():
    async with session_factory() as s, s.begin():
        await seed_catalog(s)


async def rows(shop, product=None, label=None, owner=None):
    """Shelf row ids of a shop (optionally one product's variant), on the shared shelves or a guest's."""
    async with session_factory() as s:
        q = (select(Stock.id).join(Shop, Shop.id == Stock.shop_id).join(Variant, Variant.id == Stock.variant_id)
             .join(Product, Product.id == Variant.product_id)
             .where(Shop.name == shop, Stock.user_id.is_not_distinct_from(owner)).order_by(Product.name, Variant.position))
        if product:
            q = q.where(Product.name == product, Variant.label == label)
        return [str(i) for i in await s.scalars(q)]


async def uid(email):
    async with session_factory() as s:
        return await s.scalar(select(User.id).where(User.email == email))


def add(client, stock_id, quantity=1, replace=False):
    return client.post("/api/cart/items", json={"stockId": stock_id, "quantity": quantity, "replace": replace})


PARA10 = ("Meds Pharmacy", "Paracetamol 500 mg", "10 tablets")


async def test_add_get_change_remove(client):
    await register(client)
    assert (await client.get("/api/cart")).json() == {"shop": None, "lines": [], "goodsTotal": 0, "fits": True}
    [para] = await rows(*PARA10)
    r = await add(client, para, 2)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["shop"]["category"] == "medicine"
    assert body["shop"]["name"] == "Meds Pharmacy" and body["goodsTotal"] == 6.4 and body["fits"]
    [line] = body["lines"]
    assert {k: line[k] for k in ("stockId", "product", "variant", "image", "unitPrice", "quantity", "available")} == {
        "stockId": para, "product": "Paracetamol 500 mg", "variant": "10 tablets",
        "image": "/products/paracetamol-500-mg.jpg", "unitPrice": 3.2, "quantity": 2, "available": 12}
    assert (await add(client, para, 3)).json()["lines"][0]["quantity"] == 5  # the same variant adds up
    r = await client.patch(f"/api/cart/items/{line['id']}", json={"quantity": 7})
    assert r.json()["lines"][0]["quantity"] == 7 and r.json()["goodsTotal"] == 22.4
    [ibu] = await rows("Meds Pharmacy", "Ibuprofen 200 mg", "10 tablets")
    assert len((await add(client, ibu)).json()["lines"]) == 2
    r = await client.delete(f"/api/cart/items/{line['id']}")
    assert [ln["stockId"] for ln in r.json()["lines"]] == [ibu]
    assert (await client.get("/api/cart")).json()["lines"][0]["stockId"] == ibu
    r = await client.delete("/api/cart")
    assert r.json() == {"shop": None, "lines": [], "goodsTotal": 0, "fits": True}


async def test_bad_quantities_and_the_21st_line_are_422_and_change_nothing(client):
    await register(client)
    shirts = await rows("American Eagle")
    assert len(shirts) >= 21
    for s in shirts[:20]:
        assert (await add(client, s)).status_code == 200
    before = (await client.get("/api/cart")).json()
    line = before["lines"][0]
    for q in (0, 11, -1, 1.5, "2", None):
        assert (await add(client, shirts[0], q)).status_code == 422, q
        assert (await client.patch(f"/api/cart/items/{line['id']}", json={"quantity": q})).status_code == 422, q
    assert (await add(client, shirts[0], 10)).status_code == 422  # 1 + 10 is over 10
    r = await add(client, shirts[20])
    assert r.status_code == 422 and r.json()["field"] == "stockId"
    assert (await client.get("/api/cart")).json() == before


async def test_shelves_of_another_owner_are_404(client):
    """Review focus 3: a guest posting a shared shelf row, and a registered user posting a guest's, look as unknown."""
    guest = await demo(client)
    owner = await uid(guest["email"])
    [shared], [own] = await rows(*PARA10), await rows(*PARA10, owner=owner)
    r = await add(client, shared)
    assert r.status_code == 404 and r.json()["message"] == "Product not found"
    assert (await add(client, own)).status_code == 200
    client.cookies.clear()
    await register(client)
    assert (await add(client, own)).status_code == 404
    assert (await add(client, "00000000-0000-0000-0000-000000000000")).status_code == 404
    assert (await add(client, shared)).status_code == 200


async def test_another_shop_is_409_unless_replace(client):
    await register(client)
    [para] = await rows(*PARA10)
    [croissant] = await rows("Colson Patisserie", "Butter croissant", "")
    await add(client, para, 2)
    r = await add(client, croissant)
    assert r.status_code == 409 and r.json()["code"] == "cart_other_shop"
    assert r.json()["message"] == "Your cart has items from Meds Pharmacy"
    assert r.json()["shop"]["name"] == "Meds Pharmacy"  # ApiError.extra, merged into the body
    assert r.json()["shop"]["category"] == "medicine"
    assert (await client.get("/api/cart")).json()["lines"][0]["stockId"] == para
    r = await add(client, croissant, 3, replace=True)
    assert r.status_code == 200
    assert [(ln["stockId"], ln["quantity"]) for ln in r.json()["lines"]] == [(croissant, 3)]
    assert r.json()["shop"]["name"] == "Colson Patisserie"


async def test_a_line_over_stock_is_accepted_and_does_not_fit(client):
    await register(client)
    [two] = await rows("Seaport Drugstore", "Paracetamol 500 mg", "20 tablets")  # 2 left
    r = await add(client, two, 3)
    assert r.status_code == 200
    assert r.json()["lines"][0]["available"] == 2 and r.json()["fits"] is False
    async with session_factory() as s:
        assert (await s.get(Stock, two)).quantity == 2  # adding holds and takes nothing


async def test_ten_parallel_adds_end_with_one_line(client):
    await register(client)
    [para] = await rows(*PARA10)
    results = await asyncio.gather(*(add(client, para) for _ in range(10)))  # ten requests, ten connections
    assert [r.status_code for r in results] == [200] * 10
    [line] = (await client.get("/api/cart")).json()["lines"]
    assert line["quantity"] == 10


async def test_another_users_line_is_404(client):
    await register(client)
    [para] = await rows(*PARA10)
    line = (await add(client, para)).json()["lines"][0]["id"]
    client.cookies.clear()
    await register(client, email="other@x.io")
    assert (await client.patch(f"/api/cart/items/{line}", json={"quantity": 2})).status_code == 404
    assert (await client.delete(f"/api/cart/items/{line}")).status_code == 404
    await client.delete("/api/cart")  # empties only the caller's cart
    async with session_factory() as s:
        assert (await s.get(CartItem, line)).quantity == 1
    client.cookies.clear()
    assert (await client.get("/api/cart")).status_code == 401


async def test_deleting_the_account_deletes_its_cart(client):
    await register(client)
    await add(client, (await rows(*PARA10))[0])
    me = await uid("julia@gmail.com")
    r = await client.post("/api/me/delete", json={"currentPassword": PASSWORD})
    assert r.status_code == 204
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(CartItem).where(CartItem.user_id == me)) == 0


# --- "Another buyer" (demo only): the cart's first line, as listed, becomes short by one, on the guest's own shelf

def another_buyer(client):
    return client.post("/api/cart/another-buyer")


def buy(client):
    return client.post("/api/orders", json={"address": WORTH})


async def quantities():
    async with session_factory() as s:
        return dict((await s.execute(select(Stock.id, Stock.quantity))).all())


async def test_another_buyer_is_demo_only(client):
    await register(client)
    await add(client, (await rows(*PARA10))[0], 3)
    before = await quantities()
    r = await another_buyer(client)
    assert r.status_code == 403 and r.json() == {
        "message": "Only a demo account can simulate another buyer", "field": None, "code": "demo_only"}
    assert await quantities() == before
    client.cookies.clear()
    assert (await another_buyer(client)).status_code == 401


async def test_another_buyer_makes_the_first_line_short_and_checkout_refuses_it(client):
    guest = await demo(client)
    owner = await uid(guest["email"])
    assert (await another_buyer(client)).status_code == 409  # an empty cart
    [para] = await rows(*PARA10, owner=owner)
    [ibu] = await rows("Meds Pharmacy", "Ibuprofen 200 mg", "10 tablets", owner=owner)
    await add(client, para, 3)
    await add(client, ibu, 2)
    hit, other = ibu, para  # the first line as the cart lists it: Ibuprofen before Paracetamol
    assert [ln["stockId"] for ln in (await client.get("/api/cart")).json()["lines"]] == [ibu, para]
    before = await quantities()
    r = await another_buyer(client)
    assert r.status_code == 200, r.text
    lines = {ln["stockId"]: ln for ln in r.json()["lines"]}
    assert lines[hit]["available"] == lines[hit]["quantity"] - 1 and r.json()["fits"] is False
    assert lines[other]["available"] >= lines[other]["quantity"]
    after = await quantities()
    assert {k for k in after if after[k] != before[k]} == {uuid.UUID(hit)}  # one row: the guest's own
    r = await buy(client)
    assert r.status_code == 409 and r.json()["code"] == "out_of_stock"
    assert [ln["stockId"] for ln in r.json()["lines"]] == [hit]
    async with session_factory() as s:
        await assert_never_oversold(s)


async def test_another_buyer_on_a_short_line_touches_nothing_held(client):
    """Review focus 5: the shelf has less than the line already; the stock never goes negative or under what is held."""
    guest = await demo(client)
    owner = await uid(guest["email"])
    [para] = await rows(*PARA10, owner=owner)
    await add(client, para, 4)
    assert (await buy(client)).status_code == 201  # an unpaid order now holds 4 of the guest's 30
    async with session_factory() as s:
        await s.execute(update(Stock).where(Stock.id == uuid.UUID(para)).values(quantity=5))  # 1 left
        await s.commit()
    await add(client, para, 3)  # wants 3, 1 left: already short
    r = await another_buyer(client)
    assert r.status_code == 200 and r.json()["lines"][0]["available"] == 1
    assert (await quantities())[uuid.UUID(para)] == 5  # not raised to fit 3 − 1, not lowered under what is held
    async with session_factory() as s:
        await s.execute(update(Stock).where(Stock.id == uuid.UUID(para)).values(quantity=4))  # 0 left
        await s.commit()
    r = await another_buyer(client)
    assert r.status_code == 200 and r.json()["lines"][0]["available"] == 0
    assert (await quantities())[uuid.UUID(para)] == 4
    async with session_factory() as s:
        held = await s.scalar(select(func.sum(OrderItem.quantity)).join(Order, Order.id == OrderItem.order_id)
                              .where(Order.user_id == owner, Order.payment_status == "unpaid", OrderItem.stock_id == uuid.UUID(para)))
        assert held == 4
        await assert_never_oversold(s)


async def test_another_buyer_never_touches_a_shelf_that_is_not_the_guests(client):
    """Even a cart line forged onto the shared shelves or another guest's: only the guest's own row may change."""
    await demo(client)
    async with from_ip("10.0.0.7") as other:
        b = await demo(other)
    guest = (await client.get("/api/auth/session")).json()
    me, them = await uid(guest["email"]), await uid(b["email"])
    [shared], [theirs] = await rows(*PARA10), await rows(*PARA10, owner=them)
    before = await quantities()
    async with session_factory() as s:
        s.add_all([CartItem(user_id=me, stock_id=uuid.UUID(shared), quantity=3),
                   CartItem(user_id=me, stock_id=uuid.UUID(theirs), quantity=3)])
        await s.commit()
    assert (await another_buyer(client)).status_code == 409  # no line on the guest's own shelves
    assert await quantities() == before
