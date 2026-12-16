"""A paid order's flight: a plan written once when the payment is confirmed (departure, drawn events), and a pure
function of that plan and the time. Shared by REST, WebSocket and order status; its SQL twin is orders.delivered_at."""
import math
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

HOLD_S = 30  # payment confirmed → the drone leaves; until then the order can be cancelled
WIND_SPAN = 0.05  # share of the route a headwind slows down
ARRIVING = 0.7  # share of the route where "arriving" starts
Stage = Literal["accepted", "sent", "arriving", "delivered"]


@dataclass
class FlightState:
    progress: float  # 0..1 of the route
    position: tuple[float, float]  # (lng, lat)
    stage: Stage
    eta: datetime  # departure + base duration + delays of the events so far: never goes down
    events: list[dict]  # events that have happened: {"at": datetime, "kind", "delayS"}
    stages: list[dict]  # stages reached: {"stage", "at": datetime}


def plan(order_id: uuid.UUID, duration_s: int) -> tuple[int, list[dict]]:
    """(delay_s, events): 0–2 events (1 on average), each +30..120 s, together at most half the base duration.
    Seeded by the order id, so an order always gets the same plan. An event is {"at": share of the route,
    "kind": "wind" | "hold", "delayS"}; one per half of the way, so a wind span never overlaps the next event."""
    rng = random.Random(order_id.int)
    n = rng.choices((0, 1, 2), weights=(3, 4, 3))[0]
    events, total = [], 0
    for lo, hi in sorted(rng.sample([(0.1, 0.45), (0.5, 0.85)], n)):
        e = {"at": round(rng.uniform(lo, hi), 3), "kind": rng.choice(("wind", "hold")), "delayS": rng.randint(30, 120)}
        if total + e["delayS"] <= duration_s // 2:
            events.append(e)
            total += e["delayS"]
    return total, events


def start(order, now: datetime) -> None:
    """Payment confirmed at `now`: write the flight plan into the order (the caller commits)."""
    order.delay_s, order.events = plan(order.id, order.duration_s)
    order.paid_at, order.departs_at, order.payment_status = now, now + timedelta(seconds=HOLD_S), "paid"


def _knots(order) -> tuple[list[tuple[float, float]], list[float]]:
    """(seconds since departure, share of the route) at every bend of the flight, straight lines between them;
    and the second each event happens (the drone reaches its point)."""
    d = order.duration_s
    knots, starts, t, p = [(0.0, 0.0)], [], 0.0, 0.0
    for e in order.events:
        t, p = t + (e["at"] - p) * d, e["at"]
        knots.append((t, p))
        starts.append(t)
        if e["kind"] == "hold":  # the drone hangs in place
            t += e["delayS"]
        else:  # headwind: the next WIND_SPAN of the way takes delayS longer
            t, p = t + WIND_SPAN * d + e["delayS"], p + WIND_SPAN
        knots.append((t, p))
    knots.append((float(d + order.delay_s), 1.0))
    return knots, starts


def _progress(knots, sec: float) -> float:
    for (t0, p0), (t1, p1) in zip(knots, knots[1:]):
        if sec < t1:
            return p0 + (p1 - p0) * (sec - t0) / (t1 - t0)
    return 1.0


def _reach(knots, share: float) -> float:
    """The second the drone first reaches `share` of the route."""
    for (t0, p0), (t1, p1) in zip(knots, knots[1:]):
        if p1 >= share:
            return t0 + (t1 - t0) * (share - p0) / (p1 - p0)
    return knots[-1][0]


def point_at(route: list[list[float]], progress: float) -> tuple[float, float]:
    """The point `progress` of the way along the route (by length in degrees, as the map draws it)."""
    if progress >= 1:
        return tuple(route[-1])
    seg = [math.dist(a, b) for a, b in zip(route, route[1:])]
    left = progress * sum(seg)
    for (a, b), n in zip(zip(route, route[1:]), seg):
        if left <= n:
            k = left / n if n else 0
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        left -= n
    return tuple(route[-1])


def state(order, now: datetime) -> FlightState:
    """Where a paid order's drone is at `now`. Only events that have happened are visible (and counted in the ETA)."""
    knots, starts = _knots(order)
    at = lambda sec: order.departs_at + timedelta(seconds=sec)  # noqa: E731
    end = at(order.duration_s + order.delay_s)
    events = [{"at": at(t), "kind": e["kind"], "delayS": e["delayS"]}
              for e, t in zip(order.events, starts) if at(t) <= now]
    reached = [("sent", order.departs_at), ("arriving", at(_reach(knots, ARRIVING))), ("delivered", end)]
    stages = [{"stage": "accepted", "at": order.paid_at}] + [{"stage": s, "at": t} for s, t in reached if t <= now]
    if now < order.departs_at:
        progress = 0.0
    elif now >= end:
        progress = 1.0
    else:
        progress = _progress(knots, (now - order.departs_at).total_seconds())
    eta = at(order.duration_s + sum(e["delayS"] for e in events))
    return FlightState(progress, point_at(order.route, progress), stages[-1]["stage"], eta, events, stages)
