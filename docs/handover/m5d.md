# Handover: milestone M5d (drone fleet)

State as of 2026-12-18: all the M5d code is in `main` (`09ae715`; the later fixes of section 6 up to `1d83c3a`). Open ends are in section 6; the
production check (section 7) passed on `1d83c3a`. Plan: [`docs/plans/2026-12-17-m5d-drone-fleet.md`](../plans/2026-12-17-m5d-drone-fleet.md),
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

## 6. Later fixes and open ends

| Issue | PR | Result |
|---|---|---|
| [#236](https://github.com/okriuchenkov/dronex-app/issues/236) | #240 (`1d83c3a`) | **The realtime first-tick gap is fixed.** `realtime.tick()` took the first look after a connection as the baseline, so a change committed just before it (about 0.2–3 s on a hard load or reconnect) was never announced. Now every connection gets, on its first tick, one `order` message for each of the user's orders (`Conn.greeted`, per connection, not per user). The client merges the list refetches with a 50 ms debounce (`src/api/realtime.ts`), and the `again` re-subscribe of #224 is removed from `LiveTrackingPage.tsx`. What remains: one extra list refetch per connect |
| [#241](https://github.com/okriuchenkov/dronex-app/issues/241) | #243 (`2520130`) | **Demo-card payments are limited** like mono invoices: 10 an hour per user and 30 an hour per IP (`DEMO_CARD`, `DEMO_CARD_IP`). The limit is checked before the order's row lock, and refused requests count, as on the mono path. Found while writing the threat model for this task; owner's decision 2026-12-18. It closes the "one user fills the shared fleet" gap for the demo |
| #248 | #251 (`35c4b6a`) | `GET /api/health` returns `commit` (the first 7 characters of `RENDER_GIT_COMMIT`, `null` outside Render), and `start-prod.sh` prints a `start: <UTC> <step>` line before `migrate`, `catalog`, `rules` and `serve`. Why: on 2026-12-18 the API hung after a deploy and the log could not show where |
| none | #250 (`f9e68f9`) | The Render MCP server is connected so the coordinator can read deploys, logs and metrics. It is read-only: the tools that change things and both environment-variable tools (listing returns secret values) are denied in `.claude/settings.json` |
| #253 | #254 (`7d0d720`) | **A faster start.** The image has precompiled bytecode (`UV_COMPILE_BYTECODE=1`, `compileall`), and the rules step imports pydantic-ai only when the index changed. First cold start after the deploy (2026-12-18 19:07 UTC): about 55 s → about 37 s; migrate 21 → 10 s, catalog 8 → 8 s, rules 26 → 6 s. A regular wake-up was not measured (Render's free tier had an open incident) |
| none | #257 (`03120c3`) | **The agent test rule** (owner's decision 2026-12-18): agents run only the e2e specs that cover their change, and the full suite runs in CI, which stays the merge gate. The full suite locally only when the change touches something every spec uses. Follow-ups, both open: [#258](https://github.com/okriuchenkov/dronex-app/issues/258) (one theme except screenshot tests, e2e against a production build, measured first) and [#259](https://github.com/okriuchenkov/dronex-app/issues/259) (CI shards, blocked by #258) |

**Open ends:**

- The shared fleet can still be slowed down from many accounts on many IPs; the next step would be a cap on a user's paid, undelivered orders (the threat model, "Shared-fleet abuse").
- The two residual lock risks (the demo cleanup against a payment in the same old demo account; a mono cancel that makes
  a breakdown wait while it holds the fleet lock) are in the threat model, section 7.
- #258 and #259 (test speed) are open.
- Not in this milestone (the plan): urgent orders that overtake, a breakdown in the air, a parcel not packed in time,
  several parcels on one drone, a receipt code at the door, an admin screen for the fleet.

## 7. Production check

Made on 2026-12-18, when production ran `1d83c3a` (site, API `/api/health` `commit` and `origin/main` agree).

**The `prod-check` skill, all passed:** site and `/api/health` 200; Vercel's production SHA, the API's `commit` and
`origin/main` are `1d83c3a`; the CSP `connect-src` allows the `wss:` API; the API without the site gives `403`; a forged mono
webhook gives `400`; "Try demo" gives `201`, 24 orders, each with `uahPerUsd`, drones DX-01, DX-02 and none; WebSocket: no
ticket `403`, a foreign `Origin` `403`, 5 `tick` in 6 s, a reused ticket `403`.

**Demo-account scenario** (one demo account, demo card, through the site's `/api`):

| Step | Answer |
|---|---|
| Pay order A with the demo card | `200`, DX-03, takeoff 20:22:34 UTC, 4 min |
| Pay order B right after | `200`, DX-03, takeoff 20:27:31 UTC: queued behind A on the same drone |
| Pay A again | `409`, nothing charged |
| Breakdown of B's drone (B waiting) | `200`: DX-03 is out for the 5 min repair, no other drone is free earlier, so B stays on DX-03 at 20:32:03 (the repair's end), never before its old takeoff |
| Cancel B while it waits | `200`, `cancelled`; a `refund` `success` for its payment |
| Cancel B again | `409` |

Not checked: a regular Render wake-up time (a Render free-tier incident on 2026-12-18 kept the service from waking), and the
screens of this scenario in a browser (the e2e screenshots cover them).
