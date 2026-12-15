import math
from decimal import Decimal

from app.geo import (ADDRESS_SUGGESTIONS, build_route, distance_km, flight_seconds,
                     in_service_area, price)

WORTH = (-74.0066, 40.7178)
SHOP = (-74.0139, 40.7079)


def test_price():
    assert price(0) == (Decimal("5.00"), Decimal("0.44"))
    assert price(2.5) == (Decimal("10.00"), Decimal("0.89"))


def test_service_area():
    assert in_service_area(*WORTH)
    assert not in_service_area(-73.9855, 40.7580)  # Times Square
    assert not in_service_area(-74.0431, 40.7178)  # Jersey City
    assert in_service_area(-74.0115, 40.7253)  # vertex counts as inside


def test_distance():
    assert abs(distance_km(WORTH, (-74.0170, 40.7033)) - 1.85) < 0.05


def test_flight_seconds():
    assert flight_seconds(4, 1) == 480
    assert flight_seconds(4, 0.01) == 5
    assert flight_seconds(0, 0.0001) == 1


def test_route():
    r = build_route(SHOP, WORTH)
    assert r[0] == list(SHOP) and r[-1] == list(WORTH)
    k = math.cos(math.radians(40.71))
    for a, b, c in zip(r, r[1:], r[2:]):
        h1 = math.atan2(b[1] - a[1], (b[0] - a[0]) * k)
        h2 = math.atan2(c[1] - b[1], (c[0] - b[0]) * k)
        turn = abs((h2 - h1 + math.pi) % (2 * math.pi) - math.pi)
        assert math.degrees(turn) <= 15


def test_suggestions():
    assert 8 <= len(ADDRESS_SUGGESTIONS) <= 10
    assert all(in_service_area(s["lng"], s["lat"]) for s in ADDRESS_SUGGESTIONS)
    assert any("Worth" in s["label"] for s in ADDRESS_SUGGESTIONS)
