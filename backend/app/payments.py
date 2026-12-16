"""Money of an order: its total and its transactions (models.Payment)."""
from decimal import Decimal

from app.models import Order


def total_usd(order: Order) -> Decimal:
    """What the customer pays: delivery minus the promo discount, plus taxes."""
    return order.amount - order.discount + order.taxes
