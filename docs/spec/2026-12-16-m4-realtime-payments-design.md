# M4 "Real-time and payments": the server drives the flight, ETA with events, payment via plata by mono

Status: awaiting the owner's approval (review questions are closed). Date: 2026-12-16.

## Why

Dronex is a portfolio project aimed at AI Full-Stack job openings (`docs/spec/roadmap.md`). After M3b the app lives at
https://dronex-app.vercel.app, but the "liveness" is still fake: the browser itself moves the drone by a formula from the payment time, and
payment is a button that simply sets `paid_at`. M4 makes both real:

- **Real-time**: the position, stages and ETA are broadcast by the server over WebSocket; wind and delays happen in flight, and the ETA changes.
- **Payment integration**: a real external provider in test mode, the provider's payment page, signed
  webhooks, idempotent handling, cancellation with a refund, transaction history.

This is what interviews ask about: WebSocket and authorization of a separate real-time entry point, background tasks in async
Python, webhooks (signature, retries, ordering, idempotency), money and order states.

## Owner's decisions (2026-12-16)

- **Provider: plata by mono** (monobank acquiring) in test mode. Stripe does not open accounts from Ukraine (a country
  with a business is required), and specifying another country is not allowed. The owner gets the test token at api.monobank.ua.
- **In-flight events: wind and delays**, the ETA changes.
- **Refund: cancellation before departure**: after payment is confirmed the order stands in "Accepted" for 30 seconds (the drone has not yet taken off),
  and during this time it can be cancelled with a full refund. After departure there is no cancellation.
- **Transport: WebSocket directly to Render with a one-time ticket** (approach A below).

## Goals

1. Payment: "Pay" → the plata by mono page → return to Dronex. The order counts as paid **only by a webhook** with a valid
   signature (or by a status request to mono), not by the browser's return.
2. Cancellation with a refund in the first 30 seconds after payment; the order gets the "Cancelled" state, and the money is refunded through mono.
3. Transaction history: the user's payments and refunds (amount, status, time, order).
4. The server drives the flight: once a second the drone position for their orders is sent to all of the user's open tabs;
   the stages "Accepted → Sent → Arriving → Delivered" and the ETA come from the server.
5. In-flight events: headwind and delays (+N minutes), about 1–2 per flight and not on every one; the ETA is recalculated,
   and the event is visible on the tracking screen.
6. A delivery notification arrives on any app screen (not only on tracking).
7. The flight survives API sleep and restart: the state is restored from the database, "Delivered" happens on time even if
   nobody was watching.
8. If WebSocket is unavailable, tracking does not break: polling `GET /api/orders/{id}/tracking` every 2 s and reconnecting.

## Non-goals

- Live acquiring, a sole proprietorship (FOP), real money; Stripe; Apple/Google Pay.
- Flight control by the user or the agent (project rule: the agent does not control the flight and route).
- Refund after departure, partial refund, disputes (chargeback).
- Browser/OS push notifications, e-mail about delivery.
- Scaling real-time to several API instances (Render Free is one instance).

## Anti-goals

- An order becomes paid on the browser's word (redirect, a parameter in the address, a client request without verification with mono).
- A webhook without signature verification changes the order state; a repeated or old webhook breaks the state (double payment,
  "paid" after "refunded").
- WebSocket opens someone else's orders, accepts a connection without a ticket or from a foreign site, a ticket can be used twice.
- A card number or CVV passes through our server or browser code (only the mono page).
- Secrets (`MONO_TOKEN`, `PROXY_SECRET`) in the repository, logs, site code or chat.
- The flight "freezes" or loses delays after API sleep/restart; the ETA jumps backward.

## Constraints

- Production as in M3b: Vercel (Next 16, `src/proxy.ts`) → Render Free (FastAPI, Docker, 15-minute sleep, one instance) → Neon.
  All of `/api/*` goes through the proxy with the secret (`docs/handover/m3b.md`); the M4 exception is only the WebSocket entry.
- The Vercel proxy (a rewrite to an external address), by the available data, does not pass WebSocket, so the browser goes to Render
  directly.
- New packages only with the owner's consent (allowed by the owner, see "Owner's answers").
- The mono webhook arrives at a public HTTPS address: locally (and in e2e) mono cannot reach us, so a stand-in for the mono API is needed.
- Prices in the app are in dollars (`$`); mono receives the amount in hryvnia (code 980) at a fixed rate.
- Tasks with payments, webhooks, the WebSocket ticket are 🔒 (Opus). Checks are local before the PR; the deployment QA builds and
  runs the Docker image (lesson from M3b).

## Approaches

**Payment provider (owner's decision).** ✅ plata by mono, test mode. Rejected: Stripe, unavailable from Ukraine;
LiqPay/WayForPay: the same properties (signed callback, refund), but a weaker signature (HMAC_MD5/SHA1) and a less modern
API; our own provider imitation: there is no real external integration.

**Real-time transport (owner's decision).** ✅ (A) WebSocket directly to Render: through the normal `/api` (proxy,
cookie) the browser receives a one-time ticket and opens `wss://<API>/ws?ticket=…`. Rejected: (B) SSE through the Vercel proxy: not
WebSocket, and the duration of a proxied response is limited; (C) frequent polling: real-time cannot be shown (it remains the fallback
path on disconnect).

**Where the simulator lives (coordinator's decision).** ✅ An asyncio background task inside the API (lifespan). Rejected: a separate
worker, which cannot be set up on Render Free; a separate broadcast service (Redis pub/sub): extra infrastructure with a single instance.

**Flight model (coordinator's decision).** ✅ The flight is a **function of the data in the database**, not state in memory: when
payment is confirmed the server immediately writes the flight plan: the departure time (`paid_at + 30 s`), the base duration and
pre-rolled events (moment, type, +seconds). The position, stage and ETA at any moment are computed from the plan and the
current time; the client sees only events whose moment has already come (ETA = base + delays of the events that have occurred). A background task
only broadcasts ticks and marks delivery. This way the flight trivially survives sleep and restart,
tests are deterministic (`clock.py`), and the ETA changes for the user "unexpectedly". Rejected: a simulator that keeps
state in memory and rolls events on the fly: it is lost on restart and harder to test.

## How it works

### Payment (plata by mono)

- **Creating an invoice.** `POST /api/orders/{id}/pay` (through the proxy, session) → the API calls mono "create invoice"
  (`X-Token` = `MONO_TOKEN`): the order amount (with the promo), `reference` = order id, `redirectUrl` =
  `{APP_URL}/order/{id}/paid`, `webHookUrl` = `{APP_URL}/api/payments/mono/webhook` (via the site; the proxy adds the
  secret). The response to the client is `pageUrl`, and the browser goes there. A repeated "Pay" on the same unpaid order returns the
  current invoice rather than creating a second one. The saved card remains a second method, an imitation (answer 4 below).
  The promo is applied as now (a discount on delivery only), but is redeemed only on successful payment.
- **Transactions.** A new table (`payments`): order, user, mono `invoice_id`, type (payment/refund), amount and
  currency, mono status, mono `modified_at`, creation time. No card data (except a mask from the webhook if there is one,
  only the last 4 digits).
- **Webhook.** `POST /api/payments/mono/webhook`: the `X-Sign` signature (ECDSA, SHA-256 over the raw body) is verified with mono's public
  key (`/api/merchant/pubkey`, cached; on an invalid signature, refresh the key once and verify again). An invalid
  signature → `400`, nothing changes. A valid one → update the transaction **idempotently and in order**: an event older than the
  stored `modified_at` is ignored; a repeat of the same one → `200` with no changes. Status `success` → the order is paid
  (`paid_at` = confirmation time), the flight plan is written. `failure`/`expired` → the order stays unpaid and can be
  paid again. `reversed` → the order is cancelled. The response to mono is a quick `200`; there is no heavy work in the handler.
- **Return to the app.** `/order/{id}/paid` shows "Confirming payment…" and waits for confirmation (a WebSocket message or
  order polling). If the webhook has not arrived within ~15 s, the API itself asks mono for the invoice status (the same update path
  as the webhook). A payment cancelled on the mono page → a clear message and "Pay" again.
- **Cancellation with a refund.** `POST /api/orders/{id}/cancel`: allowed while now < the departure time (30 s after
  confirmation); otherwise `409`. The API calls mono "cancel/refund" on the invoice; the order gets the "Cancelling" state, and
  "Cancelled" and the refund record come from the `reversed` webhook (or from a status request). The flight of a cancelled order does not
  begin. Promo on refund (coordinator's decision): it is not returned to the user, being one-time.
- **If the cancellation was not confirmed** (coordinator's decision during spec review). The mono "cancel" call failed or
  mono refused immediately → `502`/`409` with a clear message, the order does not change, the flight goes by plan. Mono accepted the cancellation →
  the order is "Cancelling", the flight will never begin (the plan does not shift); the final outcome of the refund comes from the webhook or
  reconciliation. If mono eventually reports that the refund did not go through, the order stays cancelled, and the refund transaction is
  "Refund failed" in the transaction history (reconciliation repeats the status request). There is no separate screen.
- **Reconciliation** (coordinator's decision): at API start and once a minute a background task asks mono for the status of invoices
  that have been in an intermediate state (`payment_pending`, "Cancelling") for more than ~1 minute, through the same update path as
  the webhook. This way a webhook lost during Render's sleep does not leave an order "hanging".
- **Promo** is tied to the order for the lifetime of the invoice (a repeated "Pay" on another order with the same promo → `409`) and
  is redeemed permanently on `success`; `failure`/`expired` release it.
- **The webhook body** is verified by raw bytes; on production make sure that the Vercel proxy passes the body unchanged
  (otherwise the signature will not match): the first item of the check.
- **Order states** (derived, as now, but with new ones): `awaiting_payment` → (`payment_pending`, while an invoice is created and
  not resolved) → `in_progress` (stages `accepted`/`sent`/`arriving`) → `delivered`; a branch `cancelling` → `cancelled`.
- **Demo data.** The seed and "Try demo" create paid orders without mono (a transaction marked "demo seed", with no
  `invoice_id`), otherwise a demo account would have to be paid for manually. A demo user's unpaid order is paid through mono.
- **A limit** on creating an invoice: per user and IP (following `limits.py`), so that "Try demo" does not flood mono with invoices.

### Flight and events

- **The flight plan** is written when payment is confirmed: `departs_at = paid_at + 30 s`, the base duration (`flight_seconds`,
  as now), events: 0–2 of them (probabilities are up to the implementer so that on average it is "1–2 per flight and not on every one"),
  each with a moment (fraction of the path), a type (`wind`: the drone flies slower, `hold`: it hovers) and +seconds (on the order of 30–120 s,
  in total no more than ~50% of the base duration). Randomness comes from a generator seeded with the order id (reproducible in
  tests).
- **Computation** (one pure function shared by REST, WebSocket and notifications): from the plan and `now` → path fraction, point on the
  route, stage, events that have occurred, ETA. Before `departs_at` the stage is `accepted` and the drone is at the store. Wind stretches
  a segment, `hold` holds the point; ETA = `departs_at` + base + the sum of the delays that have occurred; the ETA does not decrease.
- `GET /api/orders/{id}/tracking` returns the same as WebSocket (route, point, stage, events, ETA), for the fallback path.
- The SQL twin of "delivered" (`orders.delivered_at`, used by notifications) accounts for delays and cancellation.
- The order status in lists and history comes from the same function (as now from `paid_at + duration_s`, only with delays).

### WebSocket

- **Ticket.** `POST /api/realtime/ticket` (through the proxy, session) → `{ticket, url}`: a random token, a hash in the database,
  bound to the user, 30 s lifetime, one-time. `url` is `wss://<API address>/ws` (from the API setting, not from the client).
- **Entry.** `GET /ws?ticket=…` (WebSocket) is the only API path accepted **without** `X-Proxy-Secret`.
  Checks: `Origin` from `ALLOWED_ORIGINS`, the ticket exists, is unused, is not expired → redeem it and accept; otherwise
  close before accepting. A limit of connections per user (for example 5) and per IP; the IP on a direct entry to Render comes from the header that
  Render sets (uvicorn runs with `--no-proxy-headers`, otherwise all connections come from one balancer address; exactly how is
  up to the implementer, for this path only). Messages from the client are only "subscribe
  to order X" (only own orders); anything else is ignored.
- **Broadcast.** One channel per user. Once a second, the position for the in-flight orders the tab is subscribed to;
  immediately, a stage change, an event that has occurred (with the new ETA), payment confirmation, cancellation, delivery. The message format is
  JSON with a `type` field; the schema is up to the implementer (one for REST and WS, frontend types derived from it).
- **Client.** One connection per tab for the whole app (the delivery notification on any screen). On disconnect → polling
  every 2 s + reconnecting with a pause (growing up to ~30 s), with a new ticket. While the API sleeps, the M3b wake-up screen
  covers the first `/api` request.
- **Security and production.** The CSP `connect-src` is extended with the API address (`wss://…`). The Render address becomes visible in the site
  code, which is accepted (it is public anyway and answers 403 without the secret). The threat model is extended with the new entry point.
- Locally and in e2e: `ws://localhost:<API port>/ws`, the same ticket mechanism.

### Screens (design-agent, both themes, owner's approval)

- The payment sheet: a choice of method, "plata by mono" (with a test-card hint) or a saved card (labelled as an
  imitation); the promo stays.
- "Confirming payment…" after returning from mono; payment error/cancellation.
- Tracking: the "Accepted" stage with a countdown to departure and a "Cancel order" button; an in-flight event ("Headwind, +2 min")
  and an updated "Estimated time"; the "Cancelled" state.
- A delivery notification over any screen (a toast).
- Transaction history (where in the navigation, design-agent will propose; options: profile or menu).

## Owner's answers to the spec questions (2026-12-16)

1. **The mono test token** is issued on personal sign-in, without a sole proprietorship. `MONO_TOKEN` is only in `backend/.env` and in Render.
2. **New Python packages are allowed:** `websockets` (WebSocket in uvicorn) and `cryptography` (ECDSA webhook signature).
3. **Currency:** the app stays in `$`; for payment in mono the amount is converted to hryvnia at a fixed rate from a
   setting (`MONO_UAH_PER_USD`, the default value is up to the implementer); the transaction history shows both amounts.
4. **Two payment methods** in the sheet: "plata by mono" (a real test integration) and "saved card", an **imitation**,
   as now: the order is paid immediately, without a provider, but it also writes a transaction (provider `demo_card`), gets a flight
   plan and can be cancelled before departure; the refund for the imitation is instant. In the interface the imitation is labelled
   (for example "Saved card — demo, no real charge"; the text is up to design-agent). Cards in the profile stay as they are.
5. **A test-card hint** on the payment sheet when mono is chosen: "Test mode: use card …", the test card from the
   official mono documentation (verify the number during implementation).

## Verification

- pytest: webhook signature (valid/invalid/refreshed key), idempotency and ordering of webhooks, the race "webhook +
  status request", cancellation before/after departure, flight computation (events, ETA does not decrease, surviving restart),
  the ticket (one-time, expiry, another user, foreign Origin), a WebSocket subscription only to own orders.
- e2e: a stand-in for the mono API (local, with its own ECDSA test key): payment, cancellation, refund; tracking over WebSocket
  and the fallback polling; the delivery notification; both themes.
- Production (checklist in `docs/deploy.md`): payment with the mono test card, the webhook arrives via the site, cancellation with a refund,
  WebSocket on Render with a ticket, without a ticket and from a foreign Origin it is refused, the flight after sleep.

## Left to the implementer

Exact names of tables, fields and messages; probabilities and sizes of events within the given bounds; the shape of the flight plan in the database;
the mono response format and retries of calls to mono (verify against the official documentation); the design of the mono stand-in for e2e;
the split into tasks and their order (the milestone plan).
