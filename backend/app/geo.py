"""Pure geo/price helpers: service area, pricing, flight time, route geometry."""
import math
from decimal import ROUND_HALF_UP, Decimal

# (lng, lat): Lower Manhattan south of Houston St, along the shores.
SERVICE_AREA: list[tuple[float, float]] = [
    (-74.0105, 40.7285), (-74.0150, 40.7190), (-74.0190, 40.7110), (-74.0190, 40.7040),
    (-74.0160, 40.7005), (-74.0130, 40.7005), (-74.0090, 40.7020), (-74.0030, 40.7030),
    (-73.9985, 40.7085), (-73.9930, 40.7110), (-73.9830, 40.7120), (-73.9760, 40.7160),
    (-73.9735, 40.7253), (-73.9935, 40.7262),
]

ADDRESS_SUGGESTIONS: list[dict] = [
    {"label": "34 Worth St, New York", "lng": -74.0066, "lat": 40.7178},
    {"label": "1 Battery Park Plaza, New York", "lng": -74.0140, "lat": 40.7040},
    {"label": "100 Broadway, New York", "lng": -74.0110, "lat": 40.7080},
    {"label": "26 Wall St, New York", "lng": -74.0100, "lat": 40.7070},
    {"label": "233 Broadway, New York", "lng": -74.0085, "lat": 40.7130},
    {"label": "1 Centre St, New York", "lng": -74.0040, "lat": 40.7130},
    {"label": "11 Spring St, New York", "lng": -73.9960, "lat": 40.7220},
    {"label": "80 Pine St, New York", "lng": -74.0070, "lat": 40.7060},
    {"label": "195 Broadway, New York", "lng": -74.0100, "lat": 40.7100},
]


def suggest(q: str) -> list[dict]:
    """The fixed addresses whose label contains q (any case), at most 5: the order screen and the assistant."""
    q = q.strip().lower()
    return [a for a in ADDRESS_SUGGESTIONS if q in a["label"].lower()][:5]


def in_service_area(lng: float, lat: float) -> bool:
    """Ray casting; a point on the border counts as inside."""
    inside = False
    n = len(SERVICE_AREA)
    for i in range(n):
        (x1, y1), (x2, y2) = SERVICE_AREA[i], SERVICE_AREA[(i + 1) % n]
        cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lng - x1)
        if (
            abs(cross) < 1e-12 and min(x1, x2) <= lng <= max(x1, x2) and min(y1, y2) <= lat <= max(y1, y2)
        ):
            return True
        if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (lng1, lat1), (lng2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def _cents(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), ROUND_HALF_UP)


def price(km: float) -> tuple[Decimal, Decimal]:
    """(amount, taxes): 5 + 2/km, tax 8.875 %."""
    amount = _cents(Decimal(5) + 2 * Decimal(str(km)))
    return amount, _cents(amount * Decimal("0.08875"))


def flight_seconds(km: float, scale: float) -> int:
    return max(1, math.floor((km / 40 * 3600 + 120) * scale + 0.5))  # half up, not banker's


def smooth_route(points: list[list[float]] | list[tuple[float, float]], steps: int = 16) -> list[list[float]]:
    """Catmull-Rom through every point, `steps` samples per span (as smoothRoute in src/api/fixtures/route.ts)."""
    out: list[list[float]] = []
    last = len(points) - 1
    for i in range(last):
        p0, p1, p2 = points[max(i - 1, 0)], points[i], points[i + 1]
        p3 = points[min(i + 2, last)]
        for s in range(steps):
            t = s / steps
            out.append([
                0.5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t**2
                        + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t**3)
                for k in (0, 1)
            ])
    out.append(list(points[last]))
    return out


def build_route(shop: tuple[float, float], dest: tuple[float, float]) -> list[list[float]]:
    """Two control points at 1/3 and 2/3, shifted +-15 % of the length sideways: a gentle S-curve."""
    if shop == dest:  # no direction to offset along: straight two-point route
        return [list(shop), list(dest)]
    k = math.cos(math.radians((shop[1] + dest[1]) / 2))  # degrees of lng are shorter than lat
    dx, dy = (dest[0] - shop[0]) * k, dest[1] - shop[1]
    nx, ny = -dy * 0.15 / k, dx * 0.15  # perpendicular, back in lng/lat degrees
    ctrl = [
        shop,
        (shop[0] + (dest[0] - shop[0]) / 3 + nx, shop[1] + dy / 3 + ny),
        (shop[0] + (dest[0] - shop[0]) * 2 / 3 - nx, shop[1] + dy * 2 / 3 - ny),
        dest,
    ]
    return smooth_route(ctrl)
