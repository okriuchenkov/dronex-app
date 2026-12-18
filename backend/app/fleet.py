"""The drone fleet: at payment an order gets the drone that can leave earliest and a takeoff time nothing moves later.
Nothing stores "free": a drone is busy from the takeoff of each of its paid orders until arrival plus the turnaround.
Registered users share one fleet (drones.user_id null); a demo account has its own. Locks: the order (the caller's),
then the fleet's drones by id; a breakdown takes the fleet, then the broken drone's paid orders."""
import logging
import math
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, flight, orders
from app.models import Drone, Order, User
from app.settings import settings

log = logging.getLogger(__name__)
TURNAROUND_S = 60  # after arrival: the way back and a battery change
REPAIR_S = 5 * 60  # a drone that broke down on the ground is back in service after this


def turnaround() -> timedelta:
    return timedelta(seconds=TURNAROUND_S * settings.flight_scale)


def first_slot(busy: list[tuple[datetime, datetime]], earliest: datetime, length: timedelta) -> datetime:
    """The first moment from `earliest` when a drone with these busy intervals is free for `length`."""
    for start, end in sorted(busy):
        if earliest + length <= start:
            break
        earliest = max(earliest, end)
    return earliest


async def _drones(db: AsyncSession, owner: uuid.UUID | None, lock: bool) -> list[Drone]:
    q = select(Drone).where(Drone.user_id.is_not_distinct_from(owner)).order_by(Drone.id)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return list(await db.scalars(q))


async def _slot(db: AsyncSession, owner: uuid.UUID | None, now: datetime, length: timedelta,
                lock: bool, prefer: uuid.UUID | None = None) -> tuple[datetime, Drone] | None:
    """(takeoff, drone) for a flight of `length` paid at `now` in `owner`'s fleet (None: the shared one); None when
    the fleet has no drones. lock: hold the fleet till commit, so no other payment takes the same slot. Equal times
    go to the drone `prefer`, then to the lower code."""
    drones = await _drones(db, owner, lock)
    if not drones:
        return None
    # After the lock, in its own statement: it sees what the payment that held the lock before has committed.
    # ponytail: the delivered_at filter is not indexable, so this reads every paid order the fleet ever flew (via
    # ix_orders_drone_id) under the shared lock; it grows with each paid order. Upgrade: an index on
    # (drone_id, departs_at) plus departs_at > now - the longest flight, once the history is large.
    busy = {d.id: [] for d in drones}
    for drone_id, start, seconds in await db.execute(
            select(Order.drone_id, Order.departs_at, Order.duration_s + Order.delay_s)
            .where(Order.drone_id.in_(list(busy)), Order.payment_status == "paid",
                   orders.delivered_at > now - turnaround())):
        busy[drone_id].append((start, start + timedelta(seconds=seconds) + turnaround()))
    earliest = now + timedelta(seconds=flight.HOLD_S)
    slot, _, _, drone = min((first_slot(busy[d.id], max(earliest, d.unavailable_until or earliest), length),
                             d.id != prefer, d.code, d) for d in drones)
    return slot, drone


async def owner(db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID | None:
    """Whose fleet the user flies with: a demo account its own, everyone else the shared one (None)."""
    return await db.scalar(select(User.id).where(User.id == user_id, User.is_demo))


async def launch(db: AsyncSession, order: Order, now: datetime) -> None:
    """Payment confirmed at `now`: the flight plan, then the drone and takeoff time (the caller holds the order's lock
    and commits). The fleet never fails a payment: with no drones the order leaves after the usual hold."""
    flight.start(order, now)
    length = timedelta(seconds=order.duration_s + order.delay_s) + turnaround()
    slot = await _slot(db, await owner(db, order.user_id), now, length, lock=True)
    if not slot:
        log.warning("fleet has no drones: the order leaves after the usual hold")
        return
    order.departs_at, order.drone = slot
    order.drone_id = order.drone.id


async def takeoff_in_minutes(db: AsyncSession, user, duration_s: int, now: datetime) -> int:
    """An estimate without the lock for a quote: 0 when a drone is free (the usual hold), else whole minutes from now
    to the takeoff, rounded up."""
    slot = await _slot(db, user.id if user.is_demo else None, now, timedelta(seconds=duration_s) + turnaround(), False)
    if not slot or slot[0] <= now + timedelta(seconds=flight.HOLD_S):
        return 0
    return math.ceil((slot[0] - now).total_seconds() / 60)


async def break_down(db: AsyncSession, drone: Drone) -> list[Order]:
    """The drone breaks down on the ground now (read after the locks, like cancel()): out of service for REPAIR_S.
    Its paid orders that have not taken off move, in the order of their takeoff times, to the earliest slot of the
    fleet (another drone, or this one after the repair; on equal times it stays), never before their old takeoff; a
    flight in the air is untouched. A moved order's version goes up (the WebSocket `order` message); one that keeps
    its drone and time does not. Returns the orders it re-slotted. The caller commits.
    Locks: the fleet, then those orders, never an order first: launch holds an unpaid order and waits for the fleet,
    cancel holds a paid order and never takes the fleet, so neither can wait on this while holding what it waits for."""
    await _drones(db, drone.user_id, lock=True)
    # Locked after the fleet: a cancel that held one of them has committed, and its order is no longer paid here.
    # departs_at > the time before the waits: a superset of the ones still waiting after them.
    locked = await db.scalars(
        select(Order).where(Order.drone_id == drone.id, Order.payment_status == "paid", Order.departs_at > clock.now())
        .order_by(Order.departs_at).with_for_update().execution_options(populate_existing=True))
    now = clock.now()
    moving = [o for o in locked if o.departs_at > now]
    drone.unavailable_until = now + timedelta(seconds=REPAIR_S * settings.flight_scale)
    for o in moving:
        o.drone_id = None  # off the busy intervals while the new slots are chosen (flushed before _slot's query)
    for o in moving:
        old = o.departs_at
        length = timedelta(seconds=o.duration_s + o.delay_s) + turnaround()
        # `now` such that the earliest takeoff is the old one
        o.departs_at, o.drone = await _slot(db, drone.user_id, old - timedelta(seconds=flight.HOLD_S), length,
                                            lock=False, prefer=drone.id)
        o.drone_id = o.drone.id
        if (o.drone_id, o.departs_at) != (drone.id, old):  # the repair may end before its takeoff: then it stays
            o.version += 1
    return moving
