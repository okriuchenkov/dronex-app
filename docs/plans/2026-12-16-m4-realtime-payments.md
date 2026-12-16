# M4: Real-time and payments

> **For agents:** `task-planner` cuts the tasks into GitHub issues; each `### Task` is done by `dev-agent` in its own worktree,
> then by `review-agent` and `qa-agent` — see `docs/process/task-workflow.md`. Steps are `- [ ]` checklists.
> Before coding — the `ponytail` skill. A task's `Blocked by` and `Labels` lines are copied into the issue as is.
> The coordinator runs tasks with 🔒 in the heading on Opus.

**Goal:** the drone's flight is driven by the server (a plan with wind and delays, a changing ETA, updates over WebSocket), and payment goes through
plata by mono in test mode (the mono page, signed webhooks, cancellation with a refund before departure) or by simulating a
saved card, with a transaction history.

**Architecture:** when payment is confirmed, a flight plan is written to the order (`departs_at` = payment + 30 s, base
duration, pre-rolled events); position, stage, and ETA are a pure function of the plan and time (`app/flight.py`),
shared by REST, WebSocket, and the SQL statuses. Payments — a `payments` table and one idempotent update function driven by
mono data (webhook, reconciliation, post-refund check). WebSocket — a direct connection to Render with a one-time ticket; a background task
in the API broadcasts ticks, events, and delivery; reconciliation with mono is the same task, once a minute.

**Tech Stack:** FastAPI, SQLAlchemy async, PostgreSQL, Next 16; new packages (allowed by the owner 2026-12-16) —
`websockets`, `cryptography`; provider — plata by mono (monobank acquiring), test token.

**Spec:** `docs/spec/2026-12-16-m4-realtime-payments-design.md` (read together with the plan).

## Global Constraints

- New packages — only `websockets` and `cryptography` (Python, via `uv add`). No other npm/Python packages.
- Money: prices in the app are in `$` (`Numeric(10,2)`); in mono — hryvnia, `ccy=980`, amount in kopiyky
  `round(total_usd * MONO_UAH_PER_USD * 100)`; the rate is the setting `mono_uah_per_usd`.
- An order is paid **only** according to mono data (a webhook with a valid signature or an "invoice status" response), never on the browser's word.
- Departure is **30 s** after payment is confirmed (`HOLD_S = 30`); cancellation is allowed while `now < departs_at`, otherwise
  `409 "The drone has already left"`.
- Flight events: 0–2 per flight, ~1 on average, type `wind` or `hold`, each delaying 30–120 s, total ≤ 50% of the base
  duration; generator `random.Random(order.id.int)`. The ETA shown to the client never decreases.
- WebSocket ticket: `secrets.token_urlsafe(32)`, stored as sha256 in the database, valid 30 s, single-use, bound to the user.
  `/ws` is the only API path without `X-Proxy-Secret`; `Origin` — from `ALLOWED_ORIGINS`; at most 5 connections per
  user.
- Secrets (`MONO_TOKEN`, `PROXY_SECRET`) — only the owner's `backend/.env` and the Render panel; agents do not see them. The card
  number and CVV never pass through our code (only the mono page; the simulation — as in M2: only `card_id`).
- The saved-card simulation is labeled as a demo in the interface; the provider in `payments` is `demo_card`; the seed's demo data is
  `demo_seed`.
- For agents: do not touch the `dronex-*` containers, `docker compose` (even `ps`), ports 3000/8000, or the `dronex` database; the live API —
  only via `tests/e2e/e2e_db.py setup|url|drop`. Do not call api.monobank.ua with the owner's token (agents do not have it):
  tests use a mono stand-in.
- Checks before the PR: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, `npm run test:e2e` —
  green, output goes in the PR. For tasks that change the backend, QA builds the Docker image and starts `./start-prod.sh` on a clean database.

## Review Focus

1. A `success` webhook arrived twice and interleaved with an older `processing` — the order is paid once, the flight plan is not
   overwritten, the status does not roll back → test in Task 3.
2. The user taps "Cancel" in the last second before departure while the simulator tick is already at departure — either the cancel wins (and there is no flight),
   or `409` (and the flight proceeds); not both → test in Task 2 (the `departs_at` boundary via `clock`).
3. An API restart in the middle of a flight with wind already hit — after startup the ETA and position are the same as before the restart → test in Task 1.
4. A tab opened with a ticket already used by another tab, or with a foreign `Origin` — the connection is closed before
   `accept`, no data → test in Task 4.
5. A repeated "Pay" on an order with a live mono invoice — the same `pageUrl`, no second invoice is created, the promo is not charged
   twice → test in Task 3.

---

### Task 1: 🔒 Flight plan with events

**Blocked by:** —
**Labels:** type:feature

**Files:**
- Create: `backend/app/flight.py`, `backend/migrations/versions/0005_flight_plan.py`, `backend/tests/test_flight.py`
- Modify: `backend/app/models.py` (`Order`), `backend/app/orders.py`, `backend/app/routers/orders.py` (`tracking`, `out`,
  `pay` — only writing the plan), `backend/app/routers/notices.py`, `backend/app/routers/history.py`, `backend/app/seed.py`,
  `src/api/tracking.ts` (new response fields), `src/api/schema.d.ts` (`npm run gen:api`)

**Interfaces:**
- Produces: `Order.payment_status: str` — `unpaid | pending | paid | cancelling | cancelled` (server_default `unpaid`;
  migration: `paid` if `paid_at` is set); `Order.departs_at: datetime | None`; `Order.delay_s: int` (the sum of the plan's
  delays, default 0); `Order.events: list[dict]` (JSONB, `[{"at": float 0..1, "kind": "wind"|"hold", "delayS": int}]`).
  Migration for old paid orders: `departs_at = paid_at`, `delay_s = 0`, `events = []`.
- Produces: `flight.HOLD_S = 30`; `flight.plan(order_id: uuid.UUID, duration_s: int) -> tuple[int, list[dict]]`
  (`delay_s`, events); `flight.start(order: Order, now: datetime) -> None` — sets `paid_at=now`,
  `departs_at=now+HOLD_S`, `delay_s`/`events` from `plan`, `payment_status="paid"`.
- Produces: `flight.state(order: Order, now: datetime) -> FlightState` (dataclass): `progress: float`,
  `position: tuple[float, float]`, `stage: Literal["accepted","sent","arriving","delivered"]`, `eta: datetime`,
  `events: list[{"at": datetime, "kind", "delayS"}]` (only those that have occurred), `stages: list[{"stage", "at": datetime}]`.
  `arriving` — from 70% of the way. `hold` — the point stands still for `delayS` seconds; `wind` — the next segment (5% of the way) takes `delayS`
  longer. The end of the flight = `departs_at + duration_s + delay_s`.
- Produces: `orders.Status` += `payment_pending`, `cancelling`, `cancelled`; `orders.status(order, now)` via
  `payment_status` and `flight.state`; SQL `orders.delivered_at` = `departs_at + (duration_s + delay_s) seconds` only when
  `payment_status = 'paid'` (otherwise NULL).
- Produces: `GET /api/orders/{id}/tracking` → `{orderId, route, position, progress, stage, stages, events, eta,
  departsAt, status}`; `409` if the order is not paid.

- [ ] **Step 1: Failing tests** `test_flight.py` (time — the `clock` fixture):

```python
def test_plan_is_deterministic_and_bounded():   # plan(id, 600) twice → equal; over 1000 ids: 0..2 events, delay 30..120, sum ≤ 300, mean event count 0.7..1.3
def test_accepted_until_departure():             # start(now); state(now+29s).stage == "accepted", position == route[0]; state(now+31s).stage == "sent"
def test_eta_grows_only_when_event_happens():    # events in the plan; eta before the event == departs+duration; after — +delayS; stepping 1 s, eta never decreases
def test_hold_stops_and_wind_slows():            # on hold the position does not change for delayS seconds; on wind the segment is longer by delayS
def test_delivered_at_end_including_delays():    # state(departs+duration+delay_s).stage == "delivered"; one second earlier — no
def test_state_survives_reload(db):              # an order from the database after commit and a new session → the same state as before (Review Focus 3)
async def test_delivered_at_sql_matches_python(db, clock): # notices/history see delivery exactly when state().stage == "delivered"; unpaid/cancelled — never
async def test_tracking_endpoint_shape(client):  # a paid order → the response fields above; an unpaid one → 409
```

- [ ] **Step 2:** `~/.local/bin/uv run pytest tests/test_flight.py` → FAIL.
- [ ] **Step 3: Implement.** The existing `pay` (the simulation, M2) calls `flight.start`. Seed/"Try demo": paid
  orders go through `flight.start` with a past `now` (so the demo has 2 in flight and 3 delivered right away, as now). Replace the old
  `orders.STAGES`/`stages()` with `flight`. Frontend `tracking.ts`: take `position`/`stage`/`eta` from the response
  (interpolation between responses is up to the implementer), polling every 2 s — this will be the fallback path for Task 7.
- [ ] **Step 4:** the whole pytest, lint, build, e2e → PASS (the M1–M3b tracking scenarios are unchanged, except the 30 s "Accepted").
- [ ] **Step 5: Commit** `feat(backend): server flight plan with wind and delays`.

---

### Task 2: 🔒 Transactions, card simulation, and cancellation before departure

**Blocked by:** Task 1
**Labels:** type:feature

**Files:**
- Create: `backend/app/payments.py`, `backend/app/routers/payments.py`, `backend/migrations/versions/0006_payments.py`,
  `backend/tests/test_payments.py`
- Modify: `backend/app/models.py`, `backend/app/routers/orders.py` (`pay`, new `cancel`), `backend/app/seed.py`,
  `backend/app/main.py`

**Interfaces:**
- Consumes: `flight.start`, `Order.payment_status`, `Order.departs_at` (Task 1).
- Produces: the `Payment` model: `id`, `order_id`, `user_id` (cascade), `provider` (`mono|demo_card|demo_seed`), `kind`
  (`payment|refund`), `status` (mono status or `success`/`failure`), `amount_usd Numeric(10,2)`,
  `amount_uah_kop int | None`, `invoice_id str | None` (unique), `card_last4 str | None`, `provider_modified_at
  datetime | None`, `created_at`, `updated_at`.
- Produces: `POST /api/orders/{id}/pay` body `{method: "card"|"mono", cardId?, promoId?}`; `method="card"` — as in M2
  (the order is paid immediately) + `Payment(provider="demo_card", kind="payment", status="success", card_last4)`.
  `method="mono"` → `501` until Task 3.
- Produces: `POST /api/orders/{id}/cancel` → for `demo_card`: `Payment(kind="refund", status="success")`,
  `payment_status="cancelled"`, the response is the order; after departure → `409 "The drone has already left"`; not paid → `409`.
  The order row is locked `FOR UPDATE`, the boundary is `clock.now() < departs_at`.
- Produces: `GET /api/payments` → `[{id, orderId, trackingNumber, provider, kind, status, amountUsd, amountUah,
  cardLast4, createdAt}]` newest first, own only.
- Produces: `payments.total_usd(order) -> Decimal` (amount − discount + taxes) — shared with Task 3.

- [ ] **Step 1: Failing tests** `test_payments.py`:

```python
async def test_card_payment_writes_transaction(client):   # pay method=card → 200; GET /api/payments → 1 demo_card success record, amountUsd == total
async def test_cancel_before_departure_refunds(client, clock): # +29 s → cancel 200, status "cancelled", refund success; tracking → 409; never delivered
async def test_cancel_after_departure_409(client, clock):  # +30 s → 409 "The drone has already left", status in_progress
async def test_cancel_race_with_departure(client, clock):  # cancel exactly on the boundary: either cancelled with no flight, or 409 and a flight (Review Focus 2)
async def test_cancel_foreign_or_unpaid(client):          # someone else's order → 404; unpaid → 409
async def test_payments_isolated(client):                 # B does not see A's transactions
async def test_seed_payments_are_demo_seed(client):       # "Try demo": paid orders have a Payment with provider demo_seed
async def test_mono_method_not_yet(client):               # method=mono → 501 (removed in Task 3)
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** implement (the promo — as in M2, not returned on cancellation).
- [ ] **Step 4:** pytest, lint, build, e2e (the payment sheet sends `method: "card"` — a minimal edit to `src/api/orders.ts`)
  → PASS. **Step 5: Commit** `feat(backend): transactions, demo card payments and cancel before departure`.

---

### Task 3: 🔒 Payment through plata by mono

**Blocked by:** Task 2
**Labels:** type:feature

**Files:**
- Create: `backend/app/mono.py`, `backend/tests/test_mono.py`, `tests/e2e/mono_stub.py`
- Modify: `backend/app/payments.py`, `backend/app/routers/payments.py`, `backend/app/routers/orders.py`,
  `backend/app/settings.py`, `backend/app/limits.py` (a rule), `backend/app/main.py` (reconciliation in lifespan),
  `backend/pyproject.toml`/`uv.lock` (`cryptography`), `backend/.env.example`, `playwright.config.ts`, `docs/deploy.md`

**Interfaces:**
- Consumes: `Payment`, `payments.total_usd`, `flight.start` (Tasks 1–2).
- Produces: the settings `mono_token: str = ""`, `mono_api_url: str = "https://api.monobank.ua"`,
  `mono_uah_per_usd: float` (the default value is up to the implementer, with a comment). An empty `mono_token` → `method="mono"`
  responds `503 "Payments are not available"`.
- Produces: `mono.create_invoice(amount_kop: int, reference: str, redirect_url: str, webhook_url: str) ->
  tuple[str, str]` (`invoiceId`, `pageUrl`); `mono.invoice_status(invoice_id) -> dict`; `mono.cancel_invoice(invoice_id,
  ext_ref: str) -> dict`; `mono.verify(body: bytes, x_sign: str) -> bool` (ECDSA SHA-256, the key from `/api/merchant/pubkey`,
  cached; on failure — refresh the key once). HTTP — `urllib` with a 10 s timeout, like `mail.py`; the request and field format —
  per the official mono documentation (check: `invoice/create`, `invoice/status`, `invoice/cancel`, `merchant/pubkey`).
- Produces: `async payments.apply_mono(db, data: dict) -> None` — the only path for changes driven by mono data
  (webhook, reconciliation, post-refund check): looks up `Payment` by `invoiceId`; a `modifiedDate` older than the stored one →
  nothing; `success` on a payment → `flight.start` (once), promo redeemed; `failure|expired` → `payment_status="unpaid"`,
  promo released; `reversed`/a successful refund → `payment_status="cancelled"`, `Payment(kind="refund")` `success`;
  a failed refund → refund `failure` ("Refund failed"), the order stays cancelled.
- Produces: `pay(method="mono")` → `200 {pageUrl}`; `payment_status="pending"`; a repeat with a live invoice → the same
  `pageUrl`; `redirectUrl = {APP_URL}/order/{id}/paid`, `webHookUrl = {APP_URL}/api/payments/mono/webhook`.
  Rate limit `mono_invoice`: 10 per hour per user and 30 per hour per IP.
- Produces: `POST /api/payments/mono/webhook` (via the proxy, no session): a bad/missing signature → `400`, otherwise
  `apply_mono` and `200`. The body is read as raw bytes.
- Produces: `POST /api/orders/{id}/payment/check` (session) — if `pending` for longer than 15 s, ask `invoice_status` and
  `apply_mono`; the response is the order. `cancel` for `mono`: `cancel_invoice`; a mono error → `502 "Could not cancel, try again"`,
  the order is unchanged; accepted → `payment_status="cancelling"`.
- Produces: reconciliation in lifespan: every 60 s all `pending`/`cancelling` older than 60 s → `invoice_status` → `apply_mono`;
  a failure is written to the log (without the token and body) and does not bring the API down.
- Produces: `tests/e2e/mono_stub.py` — a FastAPI stand-in for the mono API on its own port (its own ECDSA key, generated at
  startup): the same 4 methods and a `/pay/{invoiceId}` page with "Pay"/"Decline" buttons that sends a signed webhook to
  `webHookUrl`. In `playwright.config.ts` — a separate `webServer`; the API gets the stand-in's `MONO_API_URL` and a test
  `MONO_TOKEN`.

- [ ] **Step 1: Failing tests** `test_mono.py` (HTTP to mono — a `urllib` stub / local stand-in; the ECDSA key
  is generated in the test):

```python
async def test_mono_pay_returns_page_and_is_reused(client):   # pageUrl; a repeated pay → the same one, 1 create call (Review Focus 5)
async def test_amount_in_kopiyky(client):                      # total $12.34 at rate 41.5 → amount 51211, ccy 980
async def test_webhook_bad_signature_400(client):              # signature with a different key / without X-Sign → 400, order pending
async def test_webhook_success_starts_flight_once(client):     # success twice → one flight.start, departs_at does not change
async def test_webhook_out_of_order(client):                   # success(t2), then processing(t1) → stays paid (Review Focus 1)
async def test_webhook_failure_unpaid_and_promo_released(client) # failure → unpaid, the promo is available again
async def test_key_rotation_refetch_once(client):              # the first key is wrong → one key refresh → 200
async def test_cancel_via_mono(client, clock):                 # cancel → cancelling; reversed webhook → cancelled + refund success
async def test_cancel_mono_error_keeps_order(client, clock):   # mono 500 on cancel → 502, order paid, flight per plan
async def test_refund_failed_kept_cancelled(client, clock):    # the refund outcome is a failure → order cancelled, refund failure
async def test_reconcile_picks_stuck_pending(client, clock):   # pending > 60 s, no webhook → reconciliation → paid
async def test_mono_disabled_503(client, monkeypatch):         # mono_token empty → 503
async def test_invoice_rate_limit(client): ...                 # the 11th invoice in an hour → 429
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** implement; `docs/deploy.md`: `MONO_TOKEN`, `MONO_UAH_PER_USD` in Render,
  where to get the test token (the owner), checking the webhook through the site.
- [ ] **Step 4:** pytest, lint, build, e2e → PASS; the Docker image starts (`./start-prod.sh`) without `MONO_TOKEN`.
- [ ] **Step 5: Commit** `feat(backend): plata by mono payments with signed webhooks`.

---

### Task 4: 🔒 WebSocket: ticket, broadcast, delivery

**Blocked by:** Task 1
**Labels:** type:feature

**Files:**
- Create: `backend/app/realtime.py`, `backend/app/routers/realtime.py`, `backend/migrations/versions/0007_realtime_tickets.py`,
  `backend/tests/test_realtime.py`
- Modify: `backend/app/errors.py` (`_Boundaries` for `scope["type"] == "websocket"`), `backend/app/main.py`,
  `backend/app/settings.py`, `backend/app/cleanup.py`, `backend/pyproject.toml`/`uv.lock` (`websockets`)

**Interfaces:**
- Consumes: `flight.state`, `Order.payment_status` (Task 1).
- Produces: the setting `public_ws_url: str = ""` (empty → `ws://localhost:8000/ws`; in production — `wss://<Render>/ws`).
- Produces: `POST /api/realtime/ticket` (session, via the proxy) → `{ticket, url}`; the `realtime_tickets` table
  (`token_hash`, `user_id`, `expires_at`, `used_at`); cleanup of anything older than a day — in `cleanup.run`.
- Produces: `WS /ws?ticket=…`: `_Boundaries` lets it through without the secret but checks `Origin` (not in
  `ALLOWED_ORIGINS`/`APP_URL` → close with code 1008 before `accept`); the ticket is consumed atomically (`UPDATE … WHERE used_at IS
  NULL AND expires_at > now RETURNING`); more than 5 connections for a user → 1008. The IP for the per-IP limit on this path —
  decided by the implementer (Render sets its own header; trust it only on `/ws`), the limit is 20 connections per IP.
- Produces: the protocol (JSON, field `type`). Client → server: `{"type":"subscribe","orderId"}` (someone else's/nonexistent — silently
  ignored). Server → client: `{"type":"tick","orderId","position","progress","stage","eta"}` once per second for
  subscribed orders in flight; `{"type":"event","orderId","event":{at,kind,delayS},"eta"}` at the moment of the event;
  `{"type":"stage","orderId","stage","at"}`; `{"type":"order","orderId","status"}` when `payment_status` changes;
  `{"type":"delivered","orderId","trackingNumber"}` — to all of the user's tabs for any of their orders.
  The Pydantic message models live in `realtime.py` and reach OpenAPI (`gen:api`) as schemas.
- Produces: a background broadcast task in lifespan (one per process): no more than 1 DB query per second per connected
  user; the failure of one connection does not bring down the others.

- [ ] **Step 1: Failing tests** `test_realtime.py` (Starlette `TestClient.websocket_connect`):

```python
def test_ticket_once_and_expires(client, clock):    # a second connection with the same ticket → closed; +31 s → closed (Review Focus 4)
def test_foreign_origin_rejected(client):           # Origin https://evil.test → closed before accept
def test_ws_needs_no_proxy_secret_but_api_does(client, monkeypatch): # PROXY_SECRET set: /ws with a ticket → open; /api/... without the secret → 403
def test_subscribe_only_own_orders(client):         # subscribing to someone else's order → not a single tick for it
def test_tick_event_and_delivered(client, clock):   # a paid order: a tick every 1 s; on an event — an event with a grown eta; at the end — delivered
def test_order_status_message(client, db):          # the order's payment_status changes in the database (paid → cancelled) → {"type":"order","status":"cancelled"} within 1 s
def test_connection_cap(client):                    # the user's 6th connection → 1008
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** implement. **Step 4:** pytest, lint, build, e2e → PASS; the Docker image
  starts, `/ws` accepts a connection (uvicorn with `websockets`).
- [ ] **Step 5: Commit** `feat(backend): realtime flights over WebSocket with one-time tickets`.

---

### Task 5: Mockups for payment, tracking with events, and transaction history

**Blocked by:** —
**Labels:** type:design, needs-design

**Files:**
- Create: `docs/design/m4/index.html`, `docs/design/m4/notes.md`

- [ ] **Step 1:** both themes, 390 px frames, tokens — `docs/design/README.md`, texts — English:
  the payment sheet with a method choice ("plata by mono" + the hint "Test mode: use card …"; "Saved card" marked as
  a simulation with no charge) and the promo; "Confirming payment…" and "Payment didn't go through" (the "Pay" button again); tracking — the
  "Accepted" stage with a countdown to departure and "Cancel order", the cancellation confirmation, the "Cancelled" state; an in-flight event
  ("Headwind, +2 min" / "Holding position, +1 min") and the updated "Estimated time"; the "Delivered" toast over any
  screen; the transaction history (payment/refund, amount in `$` and ₴, statuses including "Refund failed") and where it fits into
  the navigation (a proposal).
- [ ] **Step 2:** the coordinator publishes it to the owner, edits until approved; `notes.md` — the owner's decisions.
- [ ] **Step 3: Commit** `design: M4 payments, flight events and transactions`.

---

### Task 6: Frontend: payment, cancellation, transaction history

**Blocked by:** Task 3, Task 5
**Labels:** type:feature

**Files:**
- Create: `src/app/order/[id]/paid/page.tsx`, `src/components/TransactionsPage/*`, `src/app/(app)/transactions/page.tsx`
  (or the path from the mockup), `src/api/payments.ts`, `tests/e2e/payments.spec.ts`
- Modify: `src/components/PaymentSheet/*`, `src/components/LiveTrackingPage/*`, `src/api/orders.ts`, `src/api/index.ts`,
  navigation per the mockup

**Interfaces:**
- Consumes: `pay {method}`, `cancel`, `payment/check`, `GET /api/payments` (Tasks 2–3); the mono stand-in (Task 3).

- [ ] **Step 1: Failing e2e** `payments.spec.ts` (both themes, 375 px):
  mono payment → the stand-in page "Pay" → `/order/{id}/paid` "Confirming payment…" → tracking "Accepted" with a countdown;
  "Decline" → "Payment didn't go through" and "Pay" again; payment with the simulated card → straight to tracking; "Cancel order" in
  the first 30 s → "Cancelled", the transaction history shows the payment and the refund; after departure there is no button; the transaction history — `$`/₴
  amounts and statuses per the mockup; screenshots in `test-results/screens/`.
- [ ] **Step 2:** `npm run test:e2e -- payments.spec.ts` → FAIL. **Step 3:** implement per the mockup.
- [ ] **Step 4:** pytest, lint, build, the whole e2e → PASS. **Step 5: Commit** `feat: mono payments, cancel and transactions UI`.

---

### Task 7: Frontend: real-time tracking and delivery notification

**Blocked by:** Task 4, Task 5
**Labels:** type:feature

**Files:**
- Create: `src/api/realtime.ts`, `src/components/DeliveredToast/*`, `tests/e2e/realtime.spec.ts`
- Modify: `src/api/tracking.ts`, `src/components/LiveTrackingPage/*`, `src/app/layout.tsx` (or `(app)/layout.tsx`),
  `src/lib/csp.ts`, `src/proxy.ts`

**Interfaces:**
- Consumes: `POST /api/realtime/ticket`, the `/ws` protocol (Task 4); `GET /api/orders/{id}/tracking` (Task 1).
- Produces: `realtime.ts` — one connection per tab: `subscribe(orderId, onMessage) -> () => void`,
  `onDelivered(cb) -> () => void`; on a drop — poll `tracking` every 2 s and reconnect with a new ticket with a pause of
  1, 2, 4 … up to 30 s. CSP `connect-src` += the WebSocket origin of the API, derived from `API_URL` on the server (`https→wss`,
  `http→ws`), without a blanket `ws:` in production.

- [ ] **Step 1: Failing e2e** `realtime.spec.ts`: tracking receives a `tick` over WebSocket (the point moves without `tracking`
  requests); an event → a "Headwind, +N min" line and a grown "Estimated time"; the WebSocket is closed (`page.routeWebSocket`
  drops the connection) → `tracking` polling every 2 s, then reconnection; a "Delivered" toast on `/profile` while the order
  finishes its flight (`FLIGHT_SCALE` is small); console without CSP violations; both themes.
- [ ] **Step 2:** FAIL. **Step 3:** implement per the mockup. **Step 4:** pytest, lint, build, the whole e2e → PASS.
- [ ] **Step 5: Commit** `feat: realtime tracking and delivered toast`.

---

### Task 8: 🔒 M4 deployment and production verification

**Blocked by:** Task 6, Task 7
**Labels:** type:chore, owner

**Files:**
- Modify: `docs/deploy.md` (M4 checklist), `docs/security/threat-model.md` (the `/ws` entry point, the mono webhook, money),
  `docs/handover/m4.md` (create), `README.md`, `docs/spec/roadmap.md`, `CLAUDE.md` (structure)

- [ ] **Step 1 (owner):** in Render — `MONO_TOKEN` (test), `MONO_UAH_PER_USD`, `PUBLIC_WS_URL`
  (`wss://dronex-api-naxe.onrender.com/ws`); Save and deploy.
- [ ] **Step 2 (coordinator, production):** the webhook body reaches the API through the site byte for byte (the signature matches); payment with a mono
  test card → "Accepted" → flight; "Decline" → "Pay" again; cancellation before departure → "Cancelled", the refund in the history; after departure —
  no button, API `409`; `/ws` without a ticket, with a used ticket, from a foreign `Origin` → refused; `/api/*` bypassing the site
  is still `403`; a flight with an event — the ETA grows; the delivery toast on another screen; a flight after the API's sleep survives to
  "Delivered"; console without CSP violations; both themes.
- [ ] **Step 3:** threat model, handover M4, README (payment and real-time), roadmap M4 ✅.
- [ ] **Step 4: Commit** `docs: M4 deploy and prod check`.
