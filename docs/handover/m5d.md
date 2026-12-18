# Handover: milestone M5d (drone fleet)

State as of 2026-12-18: all the M5d code is in `main` (`09ae715`). Open ends are in section 6; the production check
(section 7) is not made yet. Plan: [`docs/plans/2026-12-17-m5d-drone-fleet.md`](../plans/2026-12-17-m5d-drone-fleet.md),
decision: [ADR 0004](../adr/0004-drone-fleet-fixed-slots.md), threat model:
[`docs/security/threat-model.md`](../security/threat-model.md) ("Drone fleet (M5d)"), mockups and texts:
[`docs/design/m5d/`](../design/m5d/notes.md), previous milestone: [`m5c.md`](m5c.md).

Why: drones are a limited resource. When all of them are busy, a paid order waits for its turn, and the user sees the
exact takeoff time and the drone's name.

## 1. What was done

| Task | PR | Result |
|---|---|---|
| #216 M5d.1 | #221 | Mockups (design-agent): 11 screens in both themes and the exact texts, `docs/design/m5d/` |
| #217 M5d.2 🔒 | #222 | `app/fleet.py` (`first_slot`, `launch`, `takeoff_in_minutes`), migration `0014`, the shared fleet and the demo fleets, `OrderOut.drone`, `TrackingOut.drone`, `QuoteOut.takeoffInMinutes` |
| #218 M5d.3 🔒 | #223 | `fleet.break_down`, `POST /api/orders/{id}/breakdown` (demo accounts only), the race rules of section 5 |
| #219 M5d.4 | #224 | The waiting line on the order screen and in the address-change preview, the map (drone row, waiting sentence, breakdown notice, demo box), the home card, `OrderOut.departsAt`, e2e `tests/e2e/fleet.spec.ts` |
| #220 M5d.5 | this PR | ADR 0004, threat model, `CLAUDE.md`, README, roadmap, this handover, production check |

## 2. How it works

- A drone is busy with an order from takeoff until arrival plus a turnaround of 60 s (`TURNAROUND_S`, scaled by
  `FLIGHT_SCALE`). Nothing stores "free": it follows from the drone's `paid` orders, so a cancel frees the gap by itself.
- When a payment is confirmed, `fleet.launch` (called from `pay()`, `payments.apply_mono` and `seed.fill_demo`) locks
  the fleet's drones, takes the earliest gap that fits the flight, and writes `drone_id` and `departs_at`. The earliest
  takeoff is the usual 30 s after payment. Equal times go to the lower drone code.
- Registered users share one fleet (`drones.user_id IS NULL`, `FLEET_SIZE`, 5 by default; `seed_catalog` adds missing
  drones and never deletes any). A demo account has its own DX-01 to DX-03; its two seeded orders in the air hold DX-01
  and DX-02. Julia's seeded orders take no drone.
- A fleet with no drones never fails a payment: the order leaves after the 30 s hold with no drone, and a warning is
  logged. Orders paid before the migration keep flying with no drone, and the map shows no drone row for them.
- The cancel window is still `now < departs_at`, so a waiting order can be cancelled with a full refund until its
  takeoff, not only for 30 s.
- A breakdown (demo accounts only) puts the order's drone out of service for 5 minutes (`REPAIR_S`, scaled). Its paid
  orders that have not taken off move to the earliest slot of the fleet, never before their old takeoff. A moved order
  gets `version + 1`, which sends the M5c `order` WebSocket message.

## 3. API

- `QuoteOut.takeoffInMinutes`: `0` when a drone is free (the order leaves after the usual 30 s), otherwise whole minutes
  from now to the takeoff, rounded up. It is an estimate made without the lock.
- `OrderOut.drone` and `TrackingOut.drone`: the drone's code or `null`. `OrderOut.departsAt` (added in #224 for the
  home chip "Leaves 2:15 PM").
- `POST /api/orders/{id}/breakdown` → **`TrackingOut`**: the order's tracking after the breakdown (`departsAt`, `drone`,
  `status`, …). The map already holds the old tracking, so it compares the two for the notice. `403` `demo_only` for a
  registered account; `404` for a foreign or unknown order; `409` when the order is not paid, has no drone, has taken
  off, or lost the race to a cancel.
- Assistant: `get_order_tracking` returns `drone`.

## 4. Migration

`0014_drones`: the `drones` table (`(user_id, code)` unique with `NULLS NOT DISTINCT`, `user_id` → `users`
`ON DELETE CASCADE`, `unavailable_until`) and `orders.drone_id` (nullable, `ON DELETE SET NULL`, indexed). Test:
`test_fleet.py::test_migration_0014_with_flights_in_the_air`.

## 5. Decisions and deviations

**Owner's decisions, 2026-12-17** (the plan):

- The slot is fixed at once, at payment. There is no queue to re-sort and no background job.
- Somebody else's order never moves a promised takeoff time. Medicine does not overtake other orders.
- Each demo account has its own 3 drones, and 2 of them are already in the air: the first new order leaves at once,
  the second one waits a few minutes.
- Registered users share one fleet.
- A drone can break down only before takeoff.

**Owner's decisions, 2026-12-18** (the mockups, [`docs/design/m5d/notes.md`](../design/m5d/notes.md)):

1. Both forms stay: a clock time on the map ("Yours leaves at 2:15 PM") and a duration on the order screen ("about 4 min").
2. The breakdown notice is not stored: it appears when the takeoff time changes on the open map and goes away on reload.
3. If no other drone is free after a breakdown, the notice says "Your order will leave with the next free drone at 2:21 PM."
4. The home chip shows the takeoff time ("Leaves 2:15 PM"), plus the muted line "Waiting for a drone".

**Deviations and choices the plan left open:**

- **The seeded unpaid demo order flies its real route time.** `FD554385773PW` used to have a 3 h flight. Paid first
  from Home, it held DX-03 for 3 h, and every next order waited as long. It now gets
  `flight_seconds(distance_km(shop, address), flight_scale)` (206 s at scale 1). The two orders already in the air stay
  at 3 h. Test: `test_fleet.py::test_demo_seeded_order_then_a_new_one_waits_minutes`.
- **The breakdown race rules** (review of #223):
  - A breakdown that loses to a cancel answers `409` with no side effect: the endpoint rolls back, the drone stays in
    service and no order moves.
  - `now` is read after the locks, like in `cancel()`, so "has it taken off" is decided at the moment the breakdown
    really happens.
  - On equal times the order keeps its own drone (`prefer` in `_slot`), then the lower code wins. An order whose drone
    is repaired before its takeoff keeps its drone and time; its version does not change and no message is sent.
  - Test: `test_fleet.py::test_breakdown_racing_cancel` (25 parallel pairs a run; it fails when the orders' `FOR UPDATE`
    is removed from `break_down`).
- **The breakdown endpoint answers `TrackingOut`**, not `OrderOut` (section 3). The tracking builder is the shared `track(o)`.
- **`Order.drone` is a read-only `selectin` relationship.** With a writable one SQLAlchemy reordered the inserts of
  `fill_demo` and broke a foreign key. The `selectin` load takes no `FOR UPDATE`, so order locks never lock a drone.
- **The notice follows the takeoff time** (decision 2): a move to another drone at the same time is silent. The same
  drone after its repair shows the "next free drone" text.
- **`409` on the breakdown click shows no error line.** A cancelled order switches the map to the cancelled screen, and
  a takeoff hides the demo box.
- **The fleet's busy query has a `# ponytail:` ceiling** (`fleet._slot`): it reads the fleet's whole paid history under
  the lock. The upgrade is an index on `(drone_id, departs_at)`; see ADR 0004, "Known ceiling".
- **The e2e DB helper.** `tests/e2e/e2e_db.py` has a new command, `plan <order-id> <departs-in-s> <flight-s>`
  (`planOrder` in `tests/helpers.ts`): it sets a paid order's takeoff and flight time in the e2e database. At the e2e
  `FLIGHT_SCALE` a flight lasts under a second, and a breakdown can move an order only when busy times are minutes
  apart. e2e also runs with `FLEET_SIZE=50`, so parallel tests of registered users do not wait for each other.

## 6. Open ends

- **[#236](https://github.com/okriuchenkov/dronex-app/issues/236), the realtime first-tick gap: pending, not merged yet.**
  `realtime.tick()` takes the first look after a connection as the baseline, so a change committed between the page's
  last request and that look is never announced (about 0.2–3 s on a hard load or a reconnect). #224 works around it only
  for the user's own breakdown click: `LiveTrackingPage.tsx` re-subscribes (`again`). A breakdown or cancel from another
  tab, a mono webhook or an address change in that window is seen only after a reload. No data or money is at risk. The
  fix in #236: an `order` message for each of the user's orders on a connection's first tick, and `again` removed.
- **No limit on paid orders per user.** One registered user can fill the shared fleet with demo-card orders: the threat
  model, "Drone fleet (M5d)", and section 7 there. It needs the owner's decision.
- The two residual lock risks (the demo cleanup against a payment in the same old demo account; a mono cancel that makes
  a breakdown wait while it holds the fleet lock) are in the threat model, section 7.
- Not in this milestone (the plan): urgent orders that overtake, a breakdown in the air, a parcel not packed in time,
  several parcels on one drone, a receipt code at the door, an admin screen for the fleet.

## 7. Production check

_To be filled in by the coordinator after the deploy._ The plan asks for: the `prod-check` skill; then, in a new demo
account, two orders in a row (the second one waits), a breakdown, and a cancel while waiting. List what was checked and
what was not.
