"""The delivery rules text (app/rules/delivery-rules.md) states the numbers the code uses: change one in the code
without the text, or write a number into the text that is not listed here, and this fails. Only numbers written in
digits are guarded: a number written as a word ("two", "half", "four digits") is not checked."""
import re
import uuid
from datetime import timedelta
from pathlib import Path

from app import cart, cleanup, fleet, flight, geo, payments, stock
from app.routers import assistant as chat

TEXT = (Path(__file__).resolve().parent.parent / "app/rules/delivery-rules.md").read_text()
SECTIONS = dict(re.findall(r"^## (.+)\n((?:(?!^## ).*\n?)*)", TEXT, re.M))

TOPICS = ["Delivery area", "Price and taxes", "Goods and the cart", "The hold on goods", "Out of stock",
          "Cancelling an unpaid order", "Payment methods", "Promos", "Takeoff and waiting for a drone",
          "Delays", "Changing the address", "Cancelling and refunds", "Handing over a parcel", "Damaged, missing or wrong goods",
          "A parcel that did not arrive", "Returns and late deliveries", "Reporting a claim and wrong charges",
          "Incidents with a drone", "When a drone breaks down",
          "Deleting the account", "Demo accounts", "What the assistant can and cannot do"]


def _num(x) -> str:
    return f"{float(x):g}"


def facts() -> list[str]:
    """Every phrase of the text that carries a number, built from the code."""
    base = geo.price(0)[0]
    per_km = geo.price(1)[0] - base
    amount, tax = geo.price(497.5)  # far enough for cent rounding not to hide a digit of the rate
    plans = [flight.plan(uuid.UUID(int=i), 10_000)[1] for i in range(2000)]  # the limits are inline in plan()
    delays = [e["delayS"] for events in plans for e in events]
    assert chat.USER_LIMIT.window == timedelta(days=1)
    return [
        f"${_num(base)} plus ${_num(per_km)} for each kilometre",
        f"{_num(tax / amount * 100)}%",
        f"{flight.HOLD_S} seconds after the payment",
        f"needs {fleet.TURNAROUND_S} seconds",
        f"for {_num(fleet.REPAIR_S / 60)} minutes",
        f"{_num(cleanup.KEEP / timedelta(hours=1))} hours",
        f"1 to {cart.MAX_QUANTITY} items",
        f"at most {cart.MAX_LINES} lines",
        f"for {_num(stock.HOLD / timedelta(minutes=1))} minutes, so nobody",
        f"open for {_num(payments.INVOICE_VALIDITY_S / 60)} minutes",
        f"at most {max(map(len, plans))} delays",
        f"between {min(delays)} and {max(delays)} seconds",
        f"{chat.USER_LIMIT.limit} messages a day",
        # policy values of the after-delivery sections: no code path checks them (the owner's decision, 2026-12-19)
        "within 24 hours of delivery",
        "within 24 hours.",
        "within 3 days",
        "call 911",
    ]


def test_sections():
    assert list(SECTIONS) == TOPICS
    for title, body in SECTIONS.items():
        assert len(body.split()) <= 150, title
        assert "Dronex" in body, f"{title}: search returns it alone, it must say what it is about"


def test_numbers_match_the_code():
    rest = TEXT
    for fact in sorted(facts(), key=len, reverse=True):
        assert re.search(rf"(?<![\d.$]){re.escape(fact)}", TEXT), fact
        rest = rest.replace(fact, "")
    assert not re.findall(r".{0,20}\d.{0,20}", rest), "a number in the text that no fact here checks"


def test_hold_is_in_every_section_that_needs_it():
    hold = f"{flight.HOLD_S} seconds after the payment"
    for title in ("Takeoff and waiting for a drone", "Cancelling and refunds"):
        assert hold in SECTIONS[title], title


def test_goods_hold_is_in_its_section():
    assert f"for {_num(stock.HOLD / timedelta(minutes=1))} minutes" in SECTIONS["The hold on goods"]
