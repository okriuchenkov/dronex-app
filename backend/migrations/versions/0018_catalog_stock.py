"""M6b: products, variants, stock (shelves), cart_items, order_items; orders.goods_total and held_until

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision = '0018'
down_revision = '0017'

CATEGORIES = "category in ('clothes','food','animals','medicine','electronics')"


def _id():
    return sa.Column('id', pg.UUID(as_uuid=True), primary_key=True)


def _fk(name, target, *, ondelete='CASCADE', **kw):
    return sa.Column(name, pg.UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), **kw)


def upgrade() -> None:
    op.create_table(
        'products', _id(),
        sa.Column('name', sa.String(), nullable=False, unique=True),
        sa.Column('category', sa.String(), nullable=False),
        sa.Column('description', sa.String(), nullable=False),
        sa.Column('image', sa.String(), nullable=False),
        sa.Column('options', pg.JSONB(), nullable=False),
        sa.CheckConstraint(CATEGORIES))
    op.create_table(
        'variants', _id(),
        _fk('product_id', 'products.id', nullable=False),
        sa.Column('values', pg.JSONB(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.UniqueConstraint('product_id', 'values'))
    op.create_index('ix_variants_product_id', 'variants', ['product_id'])
    op.create_table(
        'stock', _id(),
        _fk('shop_id', 'shops.id', nullable=False),
        _fk('variant_id', 'variants.id', nullable=False),
        _fk('user_id', 'users.id', nullable=True),
        sa.Column('price', sa.Numeric(10, 2), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('quantity >= 0'), sa.CheckConstraint('price >= 0'),
        sa.UniqueConstraint('shop_id', 'variant_id', 'user_id', postgresql_nulls_not_distinct=True))
    op.create_index('ix_stock_shop_id', 'stock', ['shop_id'])
    op.create_index('ix_stock_variant_id', 'stock', ['variant_id'])
    op.create_index('ix_stock_user_id', 'stock', ['user_id'])  # the cascade of a demo account's deletion
    op.create_table(
        'cart_items', _id(),
        _fk('user_id', 'users.id', nullable=False),
        _fk('stock_id', 'stock.id', nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('quantity between 1 and 10'),
        sa.UniqueConstraint('user_id', 'stock_id'))
    op.create_index('ix_cart_items_stock_id', 'cart_items', ['stock_id'])
    op.create_table(
        'order_items', _id(),
        _fk('order_id', 'orders.id', nullable=False),
        sa.Column('stock_id', pg.UUID(as_uuid=True), sa.ForeignKey('stock.id'), nullable=False),  # NO ACTION
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('product', sa.String(), nullable=False),
        sa.Column('variant', sa.String(), nullable=False),
        sa.Column('unit_price', sa.Numeric(10, 2), nullable=False),
        sa.CheckConstraint('quantity > 0'))
    op.create_index('ix_order_items_order_id', 'order_items', ['order_id'])
    op.create_index('ix_order_items_stock_id', 'order_items', ['stock_id'])
    op.add_column('orders', sa.Column('goods_total', sa.Numeric(10, 2), nullable=False, server_default='0'))
    op.add_column('orders', sa.Column('held_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('orders', 'held_until')
    op.drop_column('orders', 'goods_total')
    for t in ('order_items', 'cart_items', 'stock', 'variants', 'products'):
        op.drop_table(t)
