# M5d: Drone fleet

> **For agents:** `task-planner` cuts the tasks into GitHub issues; each `### Task` is done by `dev-agent` in its own worktree, then by `review-agent` and `qa-agent`, see `docs/process/task-workflow.md`. Steps are `- [ ]` checklists. Before coding, use the `ponytail` skill. A task’s `Blocked by` and `Labels` lines are copied into the issue as is. The coordinator runs tasks with 🔒 in the heading on Opus.

**Goal:** drones are a limited resource. When all of them are busy, a paid order waits for its turn, and the user sees the exact takeoff time.

**Start when:** milestone M5c is finished. This milestone uses `orders.version` and `backend/app/order_actions.py` from it.

**Owner’s decisions (2026-12-17):**

- **The slot is fixed at once.** At the moment of payment the server picks the drone that can leave earliest and writes the takeoff time into the order. There is no queue to re-sort and no background job.
- Somebody else’s order never moves a promised takeoff time. Medicine does not overtake other orders.
- Each demo account has its own 3 drones, and 2 of them are already in the air. So the first new order leaves at once, and the second one waits a few minutes.
- Registered users share one fleet.
- A drone can break down only before takeoff.

**Tech stack:** FastAPI, SQLAlchemy async, PostgreSQL 17 row locks, Alembic, Next 16, CSS Modules, Playwright.

**Spec:** none. This plan is the whole description. The code was read at `9af167a` (`origin/main`, 2026-12-17) and checked again after M5c at `3a06e43` (2026-12-18).

**What M5c changed for this plan** (checked at `3a06e43`):

- The next free migration number is `0014`.
- `pay()` now calls `same_version(order, body.version)` after taking the order's lock. `fleet.launch` goes after that check, in place of `flight.start`.
- Lock order across the app: the users row first, then sessions, orders and anything else. Payments do not lock `users` explicitly; their inserts take KEY SHARE through the foreign key at commit.
  - Account deletion (`routers/me.py`) locks the user, then the user's orders with `NOWAIT` (55P03 → 409). It never touches the drones of the shared fleet, and demo accounts cannot be deleted through it. So "order, then fleet" in a payment adds no new deadlock with deletion.
  - `cleanup.py` deletes old demo accounts, and their drones go with them through `ON DELETE CASCADE`. That account has no payment in progress, so this does not conflict either.
- `errors.user_gone` turns a foreign-key violation on a constraint that references `users` into 401. `USER_FKS` is built from `Base.metadata`, so `drones.user_id` is covered with no extra code. `test_user_fks_are_the_database_ones` must still pass.
- The address of an unpaid order can change (`PATCH /api/orders/{id}/address`). The quote it shows comes from the same quote as the order screen, so `takeoffInMinutes` must appear in the address-change preview too (Task 1 and Task 4).
- `src/api/realtime.ts` already passes `order` messages to the order's subscribers. `tracking.ts` still reacts only to `tick`, `event` and `stage`, so the Task 4 step about `order` messages stays.

## How it works

- A drone is busy with an order from takeoff until arrival plus a turnaround of 60 seconds. The turnaround stands for the way back and a battery change.
- Nothing stores “drone is free”. It follows from the orders that are assigned to the drone and have the status `paid`. A cancelled order frees its slot by itself.
- To assign a drone, the server locks the drone rows of one fleet, reads their busy intervals, and takes the earliest gap that is long enough.
- The order of locks is always the same: first the order, then the fleet.

```python
def first_slot(busy: list[tuple[datetime, datetime]], earliest: datetime, length: timedelta) -> datetime:
    """The first moment from `earliest` when a drone with these busy intervals is free for `length`."""
    for start, end in sorted(busy):
        if earliest + length <= start:
            break
        earliest = max(earliest, end)
    return earliest
```

## Order of work

| Task | What | Blocked by |
| --- | --- | --- |
| 1 | Mockups: waiting for a drone, breakdown | none |
| 2 | 🔒 Fleet and slot at payment | none |
| 3 | 🔒 Breakdown before takeoff | Task 2 |
| 4 | Screens: waiting, drone name, breakdown | Tasks 1, 2, 3 |
| 5 | ADR, documents, production check | Task 4 |

Tasks 1 and 2 can run in parallel.

## Global Constraints

- Everything stays free. No new npm or Python packages, no background worker, no broker.
- The fleet must never make a payment fail. mono has already taken the money when the slot is chosen.
- The flight stays a pure function of the stored plan and the time (`flight.state`). The order status stays derived, not stored.
- Never copy, read or print `.env*` files. Do not touch the `dronex-*` containers, `docker compose`, ports 3000/8000 or the `dronex` database.
- Checks before the PR: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, `npm run test:e2e`. CI must be green.
- Only Task 2 adds an Alembic migration. Take the next free number when you start.
- Every new screen state works in both themes at 375 px. Colours and font come only from `docs/design/README.md`.

## Review Focus

1. Two users pay at the same moment and one drone is free. One gets it, the other gets the next slot, and no drone has two flights at once → parallel test in Task 2.
2. mono sends the same success webhook twice. The takeoff time and the drone stay the same → test in Task 2.
3. The fleet has no drones, for example in a demo account created before the migration. The payment still succeeds → test in Task 2.
4. The user cancels while the drone breaks down. The order ends as cancelled with one refund, or it has a new slot, never both → test in Task 3.
5. A user who waits for a drone can cancel with a full refund until the new takeoff time, not only for 30 seconds → test in Task 2.

## Tasks

### Task 1: Mockups for waiting and breakdown

**Blocked by:** —

**Labels:** type:design, needs-design

**Goal:** the owner approves how waiting for a drone looks before it is built.

**Files:**

- Create: `docs/design/m5d/index.html`, `docs/design/m5d/notes.md`

**Steps:**

- [ ] Order screen, step 3: a line under the flight time when no drone is free now, for example “All drones are busy. Takeoff in about 4 min.” The wording must say that the time is fixed only at payment.
- [ ] The same line in the address-change preview from M5c (`docs/design/m5c/`), when the new address's quote says no drone is free now.
- [ ] Live map before takeoff, with a drone free at once: the countdown as today, plus the drone’s name, for example “DX-03”.
- [ ] Live map while waiting: “All drones are busy. Yours leaves at 2:15 PM”, the countdown and “Cancel order”.
- [ ] Live map after a breakdown: what happened, the drone’s name and the new takeoff time.
- [ ] Demo accounts only: a small “Simulate a breakdown” action before takeoff, marked as a demo.
- [ ] The card on the home screen for a waiting order.

**Acceptance criteria:**

- [ ] Every state above is shown in the dark and in the light theme at 375 px
- [ ] Only tokens from `docs/design/README.md` are used
- [ ] `notes.md` lists the exact texts of all states
- [ ] The owner approved the mockups (`design:approved`)

**How to verify:** open `docs/design/m5d/index.html`.

### Task 2: 🔒 Fleet, and a fixed slot at payment

**Blocked by:** —

**Labels:** type:feature, security

**Goal:** every newly paid order gets a drone and a takeoff time that no other order can change.

**Context.** `flight.start(order, now)` writes the plan and sets `departs_at` to 30 seconds after payment. It is called from three places: `payments.apply_mono` (mono confirmed the payment), `pay()` in `routers/orders.py` (demo card) and `fill_demo()` in `seed.py`. `cancel()` allows a refund while `now < departs_at`, so a later takeoff makes the cancel window longer with no extra code.

**Files:**

- Create: `backend/app/fleet.py`, `backend/tests/test_fleet.py`, the next Alembic migration
- Modify: `backend/app/models.py`, `backend/app/payments.py`, `backend/app/routers/orders.py`, `backend/app/seed.py`, `backend/app/settings.py`, `backend/app/assistant.py`, `backend/app/assistant_tools.py`, `backend/tests/test_demo.py`, `backend/tests/test_mono.py`, `backend/tests/test_assistant_tools.py`, `playwright.config.ts`, `src/api/schema.d.ts` (only through `npm run gen:api`)

**Steps:**

- [ ] Failing tests first. Start with `first_slot`: no flights, a drone busy now, a gap that fits exactly, a gap that is too short, a drone free before `earliest`.
- [ ] Table `drones`: `id`, `code` (“DX-01”), `user_id` (null = the shared fleet; otherwise a demo account, `ON DELETE CASCADE`), `unavailable_until` (null = in service). `(user_id, code)` is unique with `NULLS NOT DISTINCT`.
- [ ] `orders.drone_id`: nullable, `ON DELETE SET NULL`, indexed. Old orders stay without a drone.
- [ ] `fleet.launch(db, order, now)`: call `flight.start`, then choose the slot. Both payment paths call it instead of `flight.start`. The caller commits, as today.
- [ ] Choosing a slot: lock the drones of the fleet with `SELECT … ORDER BY id FOR UPDATE`. Then, in a separate query, read their `paid` orders that are not finished yet. The second query must come after the lock, otherwise it misses what another payment has just committed.
- [ ] The length of a flight is `duration_s + delay_s` plus the turnaround. `delay_s` is already known to the server, so the promised time also holds when the flight before it meets a headwind.
- [ ] `earliest` is `now + HOLD_S`, and not before the drone’s `unavailable_until`. Equal times go to the drone with the lower code.
- [ ] `TURNAROUND_S = 60`, multiplied by `settings.flight_scale`, like the flight itself.
- [ ] A fleet without drones: `departs_at` stays 30 seconds after payment, `drone_id` stays null, and a warning goes to the log.
- [ ] `settings.fleet_size = 5` drones for the shared fleet. `seed_catalog` adds missing ones and never deletes any: it runs on every production start. e2e sets `FLEET_SIZE=50`, so that parallel tests do not wait for each other.
- [ ] `fill_demo` for a demo account: 3 drones; the two orders in flight get DX-01 and DX-02. Julia’s seeded orders get no drone, so she does not occupy the shared fleet.
- [ ] `OrderOut` and `TrackingOut` return `drone` (the code or null). `QuoteOut` returns `takeoffInMinutes`, an estimate made without a lock.
- [ ] Assistant: `get_order_tracking` returns the drone. The docstring of `cancellation_status` says “until the drone takes off”, no longer “for 30 s”.

**Acceptance criteria:**

- [ ] 10 parallel payments with a fleet of 3 drones: no drone has overlapping flights, and every order has a takeoff time. Run the test at least 20 times
- [ ] Two parallel payments with one free drone: exactly one leaves after 30 seconds
- [ ] A new demo account: the first payment leaves 30 seconds after it, the second waits for DX-03 to come back
- [ ] A new order never changes `departs_at` of another order
- [ ] Cancelling a waiting order changes no other order, and the next payment can take the free gap
- [ ] A waiting order can be cancelled with a full refund 2 minutes after payment, for `card` and for `mono`
- [ ] The same mono success webhook twice changes neither the drone nor the takeoff time
- [ ] A fleet without drones: the payment succeeds
- [ ] A demo account never uses the shared fleet, and the other way round
- [ ] Deleting an account with delivered orders works
- [ ] The migration goes up on a database that has flights in the air, and down again

**How to verify:**

```bash
cd backend && ~/.local/bin/uv run pytest tests/test_fleet.py tests/test_mono.py tests/test_pay.py
cd backend && ~/.local/bin/uv run pytest
npm run test:e2e
```

### Task 3: 🔒 Breakdown before takeoff

**Blocked by:** Task 2

**Labels:** type:feature, security

**Goal:** when a drone breaks down on the ground, its waiting orders move to the earliest drone, and the users see the new time.

**Context.** There is no admin screen and no command line in production, so a breakdown needs a visible trigger. It is a demo action for demo accounts, which touches only their own fleet. `fleet.break_down` itself works for any fleet.

**Files:**

- Modify: `backend/app/fleet.py`, `backend/app/routers/orders.py`, `backend/app/realtime.py` (only if the version from M5c is not enough), `backend/tests/test_fleet.py`, `backend/tests/test_realtime.py`, `src/api/schema.d.ts` (only through `npm run gen:api`)

**Steps:**

- [ ] Failing tests first.
- [ ] `fleet.break_down(db, drone, now)`: lock the fleet, set `unavailable_until` to 5 minutes from now (multiplied by `settings.flight_scale`), then lock the drone’s `paid` orders with `departs_at > now` and give each one a new slot, in the order of their old takeoff times.
- [ ] The new slot may be on another drone, or on the same one after the repair, whichever is earlier. It is never earlier than the old takeoff time, so nobody is surprised.
- [ ] Raise `orders.version` of every moved order. That sends the WebSocket message from M5c.
- [ ] A flight that is already in the air is not touched.
- [ ] `POST /api/orders/{id}/breakdown`: a demo account only, otherwise 403 with the code `demo_only`. The order must be `paid`, have a drone and not have left yet, otherwise 409.
- [ ] Do not take the order’s lock before the fleet’s lock here: `launch` holds an unpaid order and then waits for the fleet, and `break_down` locks only paid orders, so the two cannot block each other.

**Acceptance criteria:**

- [ ] With another free drone the order moves to it and keeps its takeoff time
- [ ] With no free drone the order leaves after the repair, and its new time is shown by `GET /tracking`
- [ ] Two waiting orders of one drone both move and do not overlap
- [ ] Orders of other drones keep their times
- [ ] A parallel cancel and breakdown end in one clean state: cancelled with one refund, or moved. Run the test at least 20 times
- [ ] A registered user gets 403, another user’s order gives 404, an order in the air gives 409
- [ ] The owner’s tab gets one `order` message for a moved order

**How to verify:** `cd backend && ~/.local/bin/uv run pytest`

### Task 4: Screens: waiting, drone name, breakdown

**Blocked by:** Task 1, Task 2, Task 3

**Labels:** type:feature

**Goal:** the user always sees why the order is waiting, which drone will bring it and when it leaves.

**Files:**

- Modify: `src/components/LiveTrackingPage/LiveTrackingPage.tsx`, its CSS module, `src/components/TakeoffCountdown/TakeoffCountdown.tsx`, `src/components/OrderDeliveryPage/OrderDeliveryPage.tsx`, `src/components/PaymentSheet/AddressChange.tsx`, `src/app/(app)/home/page.tsx`, `src/api/tracking.ts`, `src/api/orders.ts`, `src/api/types.ts`, `src/api/index.ts`, `tests/e2e/tracking.spec.ts`, `tests/e2e/order-delivery.spec.ts`

**Steps:**

- [ ] Failing e2e tests first.
- [ ] `TakeoffCountdown`: the bar runs from the payment time to the takeoff time. Today it is fixed to 30 seconds and would stay empty for a long wait.
- [ ] `tracking.ts`: an `order` message makes one full request. Today it is ignored, so a new takeoff time would not appear.
- [ ] The waiting text appears when takeoff is more than 30 seconds after payment.
- [ ] The order screen and the address-change preview (`src/components/PaymentSheet/AddressChange.tsx`) show the waiting line from `takeoffInMinutes`.
- [ ] “Simulate a breakdown” is visible only to a demo account, only before takeoff.
- [ ] After a breakdown compare the old and the new takeoff time and show the text from the mockup with `role="status"`.

**Acceptance criteria:**

- [ ] e2e, demo account: pay two orders; the second shows the waiting text and the takeoff time, and then takes off
- [ ] e2e, demo account: a breakdown changes the time on the open map without a reload
- [ ] e2e: a waiting order can be cancelled, and the transactions show the refund
- [ ] A registered user does not see the breakdown action
- [ ] An order without a drone (created before this milestone) shows no empty label
- [ ] Screenshots in both themes match the mockups

**How to verify:** `npm run lint && npm run build && npm run test:e2e`

### Task 5: ADR, documents and production check

**Blocked by:** Task 4

**Labels:** type:chore, documentation

**Goal:** the decision and its limits are written down, and the fleet works in production.

**Files:**

- Create: `docs/adr/0004-drone-fleet-fixed-slots.md`, `docs/handover/m5d.md`
- Modify: `docs/spec/roadmap.md`, `docs/security/threat-model.md`, `README.md`, `CLAUDE.md` (the list of backend modules)

**Steps:**

- [ ] ADR: a fixed slot under a lock, compared with a queue and a worker (`FOR UPDATE SKIP LOCKED`). Say what is lost: urgent orders cannot overtake, and one lock serves the whole shared fleet. Say when to change it: several fleets or cities, or many payments per second.
- [ ] Threat model: one user can occupy the shared fleet with many paid test orders. Write down the limit that applies today and whether it is enough.
- [ ] After the deploy, the coordinator checks production with the `prod-check` skill. Then, in a new demo account: two orders in a row, a breakdown, a cancel while waiting.

**Acceptance criteria:**

- [ ] The ADR names both options and the reason for the choice
- [ ] The handover lists what was checked in production and what was not
- [ ] The roadmap marks M5d as done and links its handover

**How to verify:** read the handover next to the merged PRs.

## Not in this milestone

Do not create issues for these. The answers to the interview questions describe how they would work.

- Urgent orders that overtake others.
- A breakdown in the air.
- A parcel that the shop has not packed in time.
- One drone carrying several parcels.
- A receipt code at the door.
- An admin screen for the fleet.
