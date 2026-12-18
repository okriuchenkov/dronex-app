# ADR 0004: the drone fleet gives a fixed slot at payment, under a row lock

Date: 2026-12-18. Status: accepted.

## Context

M5d makes drones a limited resource: registered users share one fleet of 5 (`FLEET_SIZE`), every demo account has its
own 3. When all drones are busy, a paid order waits, and the user must see when it will leave. Constraints (the plan's
Global Constraints): everything stays free, so no background worker and no broker; the fleet must never make a payment
fail, because mono has already taken the money when the drone is chosen; the flight stays a pure function of the
stored plan and the time (`flight.state`), and the order status stays derived.

Owner's decisions of 2026-12-17: the slot is fixed at once, somebody else's order never moves a promised takeoff time,
and medicine does not overtake other orders.

## Decision

**A fixed slot under a lock** (`backend/app/fleet.py`).

- At the moment the payment is confirmed (`pay()` for the demo card, `payments.apply_mono` for mono), `fleet.launch`
  locks the drone rows of one fleet (`SELECT … ORDER BY id FOR UPDATE`), reads their busy intervals, takes the earliest
  gap that is long enough (`first_slot`) and writes `orders.drone_id` and `orders.departs_at` in the same transaction as
  the payment.
- Nothing stores "the drone is free". A drone is busy from the takeoff of each of its `paid` orders until arrival plus a
  turnaround of 60 s. A cancelled order frees its gap by itself, with no extra code.
- A takeoff time, once written, is moved only by a breakdown of that order's own drone, and never to an earlier time.
- The lock order is one rule: the order, then the fleet. A breakdown takes the fleet, then the broken drone's paid
  orders ([threat model](../security/threat-model.md), "Drone fleet (M5d)").
- The quote's `takeoffInMinutes` runs the same search without the lock. It is an estimate; the time is fixed only at
  payment, and the screens say so.

## Rejected option: a queue and a worker

Paid orders go into a queue. A worker (or several) takes the next one with `SELECT … FOR UPDATE SKIP LOCKED`, and gives
it a drone when one comes back.

- What it gives: orders can be re-sorted until they take off, so an urgent order can overtake; workers do not block
  each other, so the throughput grows with their number; a payment never waits for another payment.
- Why not here:
  - It needs a process that runs all the time. Render Free sleeps after 15 minutes and has no worker or cron.
  - The takeoff time would not be known at payment, or it would be a promise the queue can break. The owner decided
    that a promised time never moves.
  - The cancel window (`now < departs_at`), the countdown on the map and the derived order status all read one stored
    `departs_at`. With a queue each of them needs a second state, "paid, not scheduled yet".

## What we lose

- **Urgent orders cannot overtake.** The first payment gets the earliest slot. A later, more urgent order waits behind
  it, even if the earlier order could wait.
- **One lock serves the whole shared fleet.** Every payment of a registered user waits for the same 5 rows, so payments
  are confirmed one at a time. The lock is held for two short queries and the commit. Demo accounts do not share it:
  each has its own drones.
- **Gaps are not repacked.** A cancel leaves a gap that only a later payment can take; the orders already waiting behind
  it keep their times.

## Known ceiling

`fleet._slot` carries a `# ponytail:` note. Its busy query filters by `delivered_at`, an expression that no index
covers, so it reads every paid order the fleet ever flew (through `ix_orders_drone_id`), under the shared lock. The
cost grows with each paid order. The upgrade path: an index on `(drone_id, departs_at)` and a bound
`departs_at > now - the longest flight`. Today no column gives that bound without an assumed longest flight, so the
query stays as it is until the history is large enough to measure.

## When to change

- **Several fleets or cities.** A fleet is then chosen per order, and one row lock per fleet stops being one simple
  rule. First step: lock only the fleet that serves the address. A queue per fleet comes after that.
- **Many payments per second.** When payments queue up on the fleet lock (seen as slow `pay` answers or slow webhook
  handling), move to the queue with `SKIP LOCKED` workers. This also needs a hosting that keeps a worker running.
- **Urgent orders become a requirement.** Overtaking contradicts a fixed time, so this is a product decision first.

## Consequences

- No new package, table of jobs or process. One migration (`0014`): the `drones` table and `orders.drone_id`.
- A fleet with no drones never fails a payment: the order leaves after the usual 30 s hold with no drone, and a warning
  goes to the log.
- The race tests use real separate sessions: `test_fleet.py::test_parallel_payments_never_share_a_drone`,
  `test_two_payments_one_free_drone`, `test_breakdown_racing_cancel`.
- Paid test orders of one user take slots of the shared fleet. Payments are limited per user and per IP (#241): see the
  threat model, "Drone fleet (M5d)", "Shared-fleet abuse".
- Results — [`docs/handover/m5d.md`](../handover/m5d.md).
