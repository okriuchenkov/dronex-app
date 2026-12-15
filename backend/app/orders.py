"""Order status is never stored: it is derived from paid_at + duration_s and the current time."""
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import literal_column

from app.models import Order

Status = Literal["awaiting_payment", "in_progress", "delivered"]
STAGES = (("accepted", 0.0), ("sent", 0.05), ("arriving", 0.7), ("delivered", 1.0))


def eta(order: Order) -> datetime | None:
    return order.paid_at and order.paid_at + timedelta(seconds=order.duration_s)


def status(order: Order, now: datetime) -> Status:
    if order.paid_at is None:
        return "awaiting_payment"
    return "in_progress" if now < eta(order) else "delivered"


def stages(order: Order, now: datetime) -> list[dict]:
    """Stages reached so far, each with the moment it happened."""
    if order.paid_at is None:
        return []
    at = [(s, order.paid_at + timedelta(seconds=order.duration_s * f)) for s, f in STAGES]
    return [{"stage": s, "at": t} for s, t in at if t <= now]


# SQL twin of status() == "delivered": delivered iff delivered_at <= now (NULL paid_at gives NULL, i.e. not delivered)
delivered_at = Order.paid_at + Order.duration_s * literal_column("interval '1 second'")
