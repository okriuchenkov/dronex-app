import uuid
from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (BigInteger, CheckConstraint, Computed, Date, DateTime, ForeignKey, Index, Integer, Numeric,
                        String, UniqueConstraint, false, select, text)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app import clock
from app.db import Base

_id = lambda: mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # noqa: E731
_ts = lambda **kw: mapped_column(DateTime(timezone=True), **kw)  # noqa: E731
_fk = lambda target, **kw: mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), **kw)  # noqa: E731


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, unique=True)  # stored lower-case
    password_hash: Mapped[str] = mapped_column(String)
    city: Mapped[str] = mapped_column(String, default="")
    avatar_url: Mapped[str] = mapped_column(String, default="")
    notices_read_at: Mapped[datetime | None] = _ts(nullable=True)
    notices_cleared_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())
    is_demo: Mapped[bool] = mapped_column(default=False, server_default=false())  # "Try demo": deleted after a day


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True)  # sha256
    expires_at: Mapped[datetime] = _ts()


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True)  # sha256
    created_at: Mapped[datetime] = _ts()
    expires_at: Mapped[datetime] = _ts()
    used_at: Mapped[datetime | None] = _ts(nullable=True)


class Attempt(Base):  # app/limits.py: one row per counted attempt, the key only as sha256(kind|key)
    __tablename__ = "attempts"
    __table_args__ = (Index("ix_attempts_kind_key_hash_created_at", "kind", "key_hash", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    key_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _ts()


class Shop(Base):
    __tablename__ = "shops"
    __table_args__ = (CheckConstraint("category in ('clothes','food','animals','medicine','electronics')"),)
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String, unique=True)
    category: Mapped[str] = mapped_column(String)
    address: Mapped[str] = mapped_column(String)
    lng: Mapped[float] = mapped_column()
    lat: Mapped[float] = mapped_column()


class Promo(Base):
    __tablename__ = "promos"
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    title: Mapped[str] = mapped_column(String)
    discount_percent: Mapped[int] = mapped_column(Integer)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)
    logo: Mapped[str] = mapped_column(String)
    __table_args__ = (UniqueConstraint("shop_id", "title"),)


class Drone(Base):  # app/fleet.py: busy or free follows from its paid orders, nothing stores it
    __tablename__ = "drones"
    __table_args__ = (UniqueConstraint("user_id", "code", postgresql_nulls_not_distinct=True),)
    id: Mapped[uuid.UUID] = _id()
    code: Mapped[str] = mapped_column(String)  # "DX-01"
    user_id: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True)  # null: the shared fleet; else a demo account's
    unavailable_until: Mapped[datetime | None] = _ts(nullable=True)  # null: in service


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("payment_status in ('unpaid','pending','paid','cancelling','cancelled')"),
                      UniqueConstraint("user_id", "idempotency_key", name="uq_orders_user_id_idempotency_key"))
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)  # one checkout
    shop_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shops.id", ondelete="RESTRICT"))
    tracking_number: Mapped[str] = mapped_column(String, unique=True)
    address: Mapped[str] = mapped_column(String)
    lng: Mapped[float] = mapped_column()
    lat: Mapped[float] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    taxes: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    promo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("promos.id", ondelete="SET NULL"), nullable=True)
    route: Mapped[list] = mapped_column(JSONB)  # [[lng, lat], ...]
    duration_s: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())
    paid_at: Mapped[datetime | None] = _ts(nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # +1 on a content change (address)
    # Flight plan (app/flight.py), written when the payment is confirmed
    payment_status: Mapped[str] = mapped_column(String, default="unpaid", server_default="unpaid")
    departs_at: Mapped[datetime | None] = _ts(nullable=True)
    delay_s: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # sum of the plan's event delays
    events: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    drone_id: Mapped[uuid.UUID | None] = mapped_column(  # app/fleet.py, at payment; orders paid before M5d have none
        UUID(as_uuid=True), ForeignKey("drones.id", ondelete="SET NULL"), nullable=True, index=True)
    goods_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, server_default="0")  # M6b: the lines' sum
    held_until: Mapped[datetime | None] = _ts(nullable=True)  # M6b: an unpaid order holds its goods until then
    # Read-only (fleet.launch sets drone_id and drone both): a writable one would reorder the flush's INSERTs
    drone: Mapped[Drone | None] = relationship(lazy="selectin", viewonly=True)
    # M6b: the lines (none for a delivery-only order); the database deletes them with the order
    items: Mapped[list["OrderItem"]] = relationship(lazy="selectin", passive_deletes=True,
                                                    order_by=lambda: (OrderItem.product, OrderItem.variant))


class Card(Base):
    __tablename__ = "cards"
    __table_args__ = (CheckConstraint("brand in ('visa','mastercard')"), CheckConstraint("last4 ~ '^[0-9]{4}$'"))
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    brand: Mapped[str] = mapped_column(String)
    last4: Mapped[str] = mapped_column(String(4))
    holder: Mapped[str] = mapped_column(String)
    exp: Mapped[str] = mapped_column(String(5))  # MM/YY
    is_default: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())  # "newest remaining" becomes default on delete


class PromoRedemption(Base):
    __tablename__ = "promo_redemptions"
    promo_id: Mapped[uuid.UUID] = _fk("promos.id", primary_key=True)
    user_id: Mapped[uuid.UUID] = _fk("users.id", primary_key=True)
    order_id: Mapped[uuid.UUID] = _fk("orders.id")


class Payment(Base):  # a transaction: a payment or a refund of an order (app/payments.py); no card data but last4
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("provider in ('mono','demo_card','demo_seed')"),
                      CheckConstraint("kind in ('payment','refund')"))
    id: Mapped[uuid.UUID] = _id()
    order_id: Mapped[uuid.UUID] = _fk("orders.id", index=True)
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    provider: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)  # mono's invoice status, or success/failure
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    amount_uah_kop: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invoice_id: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    page_url: Mapped[str | None] = mapped_column(String, nullable=True)  # mono's payment page of the invoice
    card_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    provider_modified_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())
    updated_at: Mapped[datetime] = _ts(default=lambda: clock.now(), onupdate=lambda: clock.now())


class RealtimeTicket(Base):  # app/realtime.py: a one-time pass for /ws, 30 s
    __tablename__ = "realtime_tickets"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    session_id: Mapped[uuid.UUID] = _fk("auth_sessions.id", index=True)  # /ws lives only as long as this session
    token_hash: Mapped[str] = mapped_column(String, unique=True)  # sha256
    expires_at: Mapped[datetime] = _ts()
    used_at: Mapped[datetime | None] = _ts(nullable=True)


class AssistantMessage(Base):  # app/routers/assistant.py: one row per question or answer
    __tablename__ = "assistant_messages"
    __table_args__ = (CheckConstraint("role in ('user','assistant')"),
                      CheckConstraint("button in ('live_map','order','cart')"))
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())
    role: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(String)
    # assistant rows only
    intent: Mapped[str | None] = mapped_column(String, nullable=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    button: Mapped[str | None] = mapped_column(String, nullable=True)
    tools: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # [{name, args}]
    usage: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    messages: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # the turn's pydantic-ai messages, for replay
    sources: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # rules headings search_rules returned (M6)
    # the card the answer proposed (M6); its status is read from the action
    action_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assistant_actions.id", ondelete="SET NULL"), nullable=True)


class AssistantAction(Base):  # app/assistant_actions.py: what the assistant proposed; only the button runs it
    __tablename__ = "assistant_actions"
    __table_args__ = (CheckConstraint("kind in ('change_address','cancel','add_to_cart')"),
                      CheckConstraint("status in ('pending','running','done','declined','expired','failed')"))
    id: Mapped[uuid.UUID] = _id()  # also the id of its LangGraph thread
    user_id: Mapped[uuid.UUID] = _fk("users.id", index=True)
    kind: Mapped[str] = mapped_column(String)
    # change_address: {order, version, address: {label, lng, lat}}; cancel: {orders: [id]};
    # add_to_cart: {stock, quantity, replace}
    payload: Mapped[dict] = mapped_column(JSONB)
    card: Mapped[dict] = mapped_column(JSONB)  # what the user sees, written by the server at the proposal
    status: Mapped[str] = mapped_column(String, default="pending", server_default="pending")
    result: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # a line per order: {order_id, ok, text, amount}
    created_at: Mapped[datetime] = _ts(default=lambda: clock.now())
    # pending: the button works until then (5 minutes); running: after it the run is taken for dead (2 minutes)
    expires_at: Mapped[datetime] = _ts()


class RuleChunk(Base):  # app/rules: one "##" section of delivery-rules.md
    __tablename__ = "rule_chunks"
    heading: Mapped[str] = mapped_column(String, primary_key=True)
    text: Mapped[str] = mapped_column(String)
    text_hash: Mapped[str] = mapped_column(String)  # sha256 of text: a changed section is embedded again
    # model and embedding are set together; NULL = not embedded (no key, or Google failed), found by full text only
    model: Mapped[str | None] = mapped_column(String, nullable=True)  # settings.rules_embedding_model of the vector
    embedding: Mapped[list[float] | None] = mapped_column(Vector(768), nullable=True)
    tsv: Mapped[str] = mapped_column(TSVECTOR,
                                     Computed("to_tsvector('english', heading || ' ' || text)", persisted=True))


class Product(Base):  # M6b: what is sold; the options name what a variant's values choose ("Size", "Color")
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("category in ('clothes','food','animals','medicine','electronics')"),)
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String, unique=True)
    category: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String)
    image: Mapped[str] = mapped_column(String)  # /products/<slug>.jpg
    options: Mapped[list] = mapped_column(JSONB)  # ["Size", "Color"]; none: one variant with empty values


class Variant(Base):  # what is counted: a product with a value for each option
    __tablename__ = "variants"
    __table_args__ = (UniqueConstraint("product_id", "values"),)
    id: Mapped[uuid.UUID] = _id()
    product_id: Mapped[uuid.UUID] = _fk("products.id", index=True)
    values: Mapped[dict] = mapped_column(JSONB)  # {"Size": "M", "Color": "Navy"}
    label: Mapped[str] = mapped_column(String)  # "M · Navy", "10 tablets" or ""
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # the order the screens show


class Stock(Base):  # a shelf row: how many of a variant a shop has had in total (app/stock.py computes what is left)
    __tablename__ = "stock"
    __table_args__ = (CheckConstraint("quantity >= 0"), CheckConstraint("price >= 0"),
                      UniqueConstraint("shop_id", "variant_id", "user_id", postgresql_nulls_not_distinct=True))
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id", index=True)
    variant_id: Mapped[uuid.UUID] = _fk("variants.id", index=True)
    user_id: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, index=True)  # null: shared shelves; else a demo account's
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int] = mapped_column(Integer)


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity between 1 and 10"), UniqueConstraint("user_id", "stock_id"))
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id")
    stock_id: Mapped[uuid.UUID] = _fk("stock.id", index=True)
    quantity: Mapped[int] = mapped_column(Integer)


class OrderItem(Base):  # a line of an order; product, variant and unit_price are the snapshot at checkout
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0"),)
    id: Mapped[uuid.UUID] = _id()
    order_id: Mapped[uuid.UUID] = _fk("orders.id", index=True)
    stock_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stock.id"), index=True)  # NO ACTION
    quantity: Mapped[int] = mapped_column(Integer)
    product: Mapped[str] = mapped_column(String)
    variant: Mapped[str] = mapped_column(String)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    # the product's photo (not a snapshot: it is not money), read with the row
    image: Mapped[str] = column_property(
        select(Product.image).join(Variant, Variant.product_id == Product.id).join(Stock, Stock.variant_id == Variant.id)
        .where(Stock.id == stock_id).scalar_subquery())
