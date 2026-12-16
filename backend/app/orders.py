"""Order status is never stored: it is derived from payment_status, the flight plan (app/flight.py) and the time."""
from datetime import datetime
from typing import Literal

from sqlalchemy import case, literal_column

from app import flight
from app.models import Order

Status = Literal["awaiting_payment", "payment_pending", "in_progress", "delivered", "cancelling", "cancelled"]
_UNPAID = {"unpaid": "awaiting_payment", "pending": "payment_pending", "cancelling": "cancelling", "cancelled": "cancelled"}


def status(order: Order, now: datetime) -> Status:
    if order.payment_status != "paid":
        return _UNPAID[order.payment_status]
    return "delivered" if flight.state(order, now).stage == "delivered" else "in_progress"


def eta(order: Order, now: datetime) -> datetime | None:
    return flight.state(order, now).eta if order.payment_status == "paid" else None


# SQL twin of status() == "delivered": delivered iff delivered_at <= now (NULL unless paid, i.e. never delivered)
delivered_at = case((Order.payment_status == "paid",
                     Order.departs_at + (Order.duration_s + Order.delay_s) * literal_column("interval '1 second'")))
