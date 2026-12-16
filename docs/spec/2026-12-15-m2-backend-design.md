# M2: Dronex backend and "Order delivery"

Status: approved by the owner 2026-12-15. Roadmap: [roadmap.md](roadmap.md), what exists after M1: [handover/m1.md](../handover/m1.md).

## Why

Dronex is a portfolio project aimed at AI Full-Stack job openings. After M1 the interface is complete, but it lives on mocks in browser memory.
M2 delivers a real full-stack: a Python backend with a database, each user has their own orders, cards and notifications,
and one new action that makes the demo come alive: the user orders a drone delivery from a partner store themselves.
On this foundation M3 hardens security, M4 adds real-time and Stripe, and M5–M6 add the AI assistant and agent,
which need real order APIs (create, view, change the address).

## Goals

- A FastAPI backend with PostgreSQL replaces the `src/api/` mocks: everything the M1 screens can do works on real data.
- Real registration and password sign-in; data is separated by user.
- A new "Order delivery" flow: store → address (a line with Mapbox suggestions) → summary (price, ETA) → order
  in the "Awaiting payment" status → payment (test) → flight → delivered.
- Price, service zone, order status and delivery stages are computed only by the server.
- Local run via Docker; backend checks (pytest) and frontend checks (lint, build, e2e) run locally before every PR.

## Non-goals (M2)

Stripe and real payments; storing cards at the provider (M4). Real-time, WebSocket, a server-side flight simulator (M4).
Security hardening: threat model, rate limiting, CSP, password recovery by e-mail (M3).
Product catalog, cart; order cancellation (the "Cancel" swipe), Top-up and Face ID; i18n; AI (M5+); deployment (M7);
CI in GitHub Actions (owner's decision 2026-12-15: not needed, checks are local).

## Anti-goals (failure, even if it "works")

- A full card number or CVV reaches the server, the database or the logs.
- A password is stored in the open or reversibly; the sign-in response reveals whether an e-mail exists.
- The browser can set the price, order status or delivery time itself.
- A user sees or changes someone else's orders, cards, notifications (including by an id from the URL).
- Secrets in the repository (DB password, tokens): only `.env` / `.env.local`, and `.env.example` in the repo.
- Screens are rewritten instead of replacing function bodies in `src/api/` (except the new "Order delivery" screens).
- Tests call the real Mapbox or depend on the network.
- Parallel agents (worktrees) share one database or one port and break each other's tests.

## Constraints

- The frontend stack is ADR 0001 unchanged. The backend per the roadmap: FastAPI, Pydantic, SQLAlchemy, PostgreSQL, pytest, Docker.
- Packages are installed only with the owner's permission (npm and Python); the list of needed ones is below, to be agreed before work starts.
- Drone flight and route cannot be controlled from the UI or API: the server sets the route and time at payment.
- Process: `docs/process/task-workflow.md`; 🔒 tasks (sign-in, passwords, sessions, cards, payment) run on Opus.
- New screens are made by design-agent and approved by the owner before layout.

## Approaches (considered)

- **A. One repository, the browser calls the same address `/api/...`, Next forwards to FastAPI**: ✅ **chosen by the owner.**
  The session cookie works without CORS or cross-domain settings; one repository for the employer and agents;
  TypeScript types are generated from the FastAPI OpenAPI, so front and back do not drift apart silently.
- **B. The browser calls FastAPI directly**: rejected: CORS and cookies across domains are a frequent source of session bugs.
- **C. A separate backend repository**: rejected: two repositories to review, and tasks that span both parts are harder.

The scenario was also chosen: ✅ "Order delivery" (store and address, no products) over "no catalog" (the demo is dead,
the M6 agent has nothing to do) and "full catalog" (a marketplace, a milestone twice as large).

## What is decided

### Structure and launch

```
backend/            FastAPI application (uv, pyproject.toml), Alembic migrations, seeds
backend/app/        code: api (routers), models (SQLAlchemy), schemas (Pydantic), services (price, zone, statuses), auth
backend/tests/      pytest
src/api/            frontend client: the same functions as in M1, now fetch to /api/...; mocks and store.ts are removed
docker-compose.yml  db (PostgreSQL) + api (FastAPI with auto-reload, migrations and seeds on start)
```

- Launch: `docker compose up` (database and API), then `npm run dev` (Next locally, fast HMR). Next forwards
  `/api/*` to FastAPI (address from an environment variable, `http://localhost:8000` by default).
- Python 3.13 in the image; dependencies via `uv`. SQLAlchemy 2 async + asyncpg; migrations via Alembic.
- Packages for approval. Python: fastapi, uvicorn, sqlalchemy, asyncpg, alembic, pydantic-settings,
  argon2-cffi, email-validator (EmailStr in Pydantic); for tests pytest, pytest-asyncio, httpx.
  npm (dev): openapi-typescript.
- Secrets and settings go in `.env` (backend, compose) and `.env.local` (Next); the repo has `.env.example` with empty values.

### Users, sign-in, sessions 🔒

- Registration: name, e-mail (unique, case-insensitive), password ≥ 8 characters. Hash: Argon2id.
- Sign-in: e-mail + password; on failure a single response "Wrong e-mail or password" without hinting at what is wrong.
- Session: a random token in the `dronex_session` cookie: HttpOnly, SameSite=Lax, Secure outside localhost, 30 days.
  The database stores a hash of the token. Logout deletes the session. State-changing requests accept only `application/json`.
- Password recovery is a stub as in M1 (the response says "we sent an e-mail", no e-mail is sent).
- The demo user Julia Mayer (`julia_mayer@gmail.com`, password from `.env`) is seeded with the M1 orders, cards,
  notifications; new users start with an empty home and an "Order delivery" button.
- Access to someone else's object by id returns 404 (not 403), so as not to confirm that it exists.

### Data

- **Partner stores**: a seed: names from the mockups (American Eagle, DXL, Colson Patisserie, Pet Supplies Plus,
  Meds Pharmacy, Samsung Service Center), category, address and coordinates inside the service zone.
- **Demo data** *(coordinator's decision)*. The demo user's orders repeat M1: tracking numbers, stores, amounts and
  taxes from the mockups are stored as is (the price formula applies only to new orders). Dates are relative to the moment of seeding:
  one order awaits payment, two are "in progress" with a long flight (hours), the rest were delivered in past months.
  The demo user is re-seeded on every API start in development mode and in e2e; other users' data
  is not touched.
- **Order**: tracking number, store, user, delivery address and coordinates, delivery amount, tax, discount, promo,
  `created_at`, `paid_at`, flight duration, route. The status is **not stored** but derived:
  no `paid_at` → `awaiting_payment`; `paid_at + duration` in the future → `in_progress`; otherwise → `delivered`.
  The stages (accepted / sent / arriving / delivered) are the same flight fractions as in M1 (0 / 5% / 70% / 100%).
- **Route** is built by the server when the order is created: a smooth curve from the store to the address (move `smoothRoute`
  from the mocks to the backend). In M4 a simulator will replace it.
- **Card** (`cards`): brand, last 4 digits, name, expiry, "default". The full number does not go to the server:
  the browser validates the number (Luhn, brand) and sends only these fields. Deletion and "default" work as in M1,
  on "Save changes".
- **Promo**: store, percentage, validity dates. Seeds with dates relative to "today" so the demo does not go stale.
  The server checks the validity period at payment. *(Coordinator's decisions:)* a promo is a discount on the delivery of any order, as
  PromoPage behaves in M1 (the store on the card is the promo's partner, not a restriction); each promo can be used once per user
  (a usage table, a repeat → 409 "Promo already used"); the Amazon promo in the seeds is replaced with a partner from the list.
  Promo validity is computed by UTC dates.
- **Notifications** are derived from the user's delivered orders ("Your Shipping Delivered"). The user has two
  timestamps: "cleared until": "Clear" hides all current notifications, as in M1; "read until": notifications
  newer than it are unread (badge), and opening the notifications screen sets it to now. *(Coordinator's decision: M1
  had no "read" mark, and opening the screen is the most expected behavior.)*
- **Profile**: name, e-mail (changing it checks uniqueness), city, avatar (static, as in M1).
- Language, theme and the Rate Us rating stay in localStorage, as in M1.

### Price, zone, time

- The service zone is a polygon of Lower Manhattan (south of Houston St); an address outside the zone gives 422
  "We don't deliver there yet" on the address field.
- The server knows "now" through a single clock function; in e2e and pytest it can be fixed or sped up
  by a setting, so time-based statuses and screenshots are deterministic.
- Delivery price = $5 + $2 per km in a straight line from the store to the address, rounded to cents; tax 8.875%;
  a promo reduces only the delivery amount (like `quote` in M1).
- Flight duration = distance / 40 km/h + 2 min preparation. For development and tests there is an acceleration multiplier
  in the settings (in e2e the flight takes seconds, like `NEXT_PUBLIC_TRACKING_DURATION_MS` in M1).
- The summary before creating an order (`POST /api/orders/quote`) and the order itself (`POST /api/orders`) compute the price on the server
  identically; the server ignores any price in the request.

### API (shape; details are up to the implementer)

REST under `/api`, JSON. Errors: `{ "message": "...", "field": "..." }` + a code → `ApiError(status, message, field)` on the frontend.
Resources: `auth` (register, login, logout, session), `me` (profile), `cards`, `shops`, `orders`
(list, search by tracking number, get, quote, create, pay), `orders/{id}/tracking` (route, stages, time),
`history` (delivered, search by number and store, **cursor** pagination, newest first), `promos`, `notices`.
Payment: `POST /api/orders/{id}/pay` with `cardId` and an optional `promoId`; CVV is checked in the browser by format and
is sent nowhere (until Stripe in M4); a repeat payment gives 409, and in a race of two payments one wins (row lock).

### Frontend

- `src/api/*`: the same function names; the bodies are `fetch` to `/api/...`. Types come from OpenAPI (`openapi-typescript`),
  the manual M1 types are removed. `useApi` stays; instead of `commit()`, the cache is reset after state-changing requests.
- `RequireSession` asks the server for the session (`/api/auth/session`), 401 → `/sign`.
- Tracking: `subscribeTracking` takes the route and time from the server and computes the position in the browser from `paid_at` and
  the duration (it draws only the position; the status comes from the server). The map and animation stay as they are.
- Address suggestions come from Mapbox Search in the browser with the same public token, with the search limited to the zone area.
  A Mapbox error shows a clear message, not an empty list. *(Coordinator's decisions:)* the browser sends the chosen
  suggestion: the address text and the point's coordinates; the server trusts the point as the delivery location that the
  user chose themselves, but checks the zone itself and computes the price and time from it (delivery services with a pin
  on the map work the same way; a server-side check of the point via Mapbox is a candidate for M3). Without a token (a fresh clone, e2e), instead of Mapbox
  the suggestions come from a short list of addresses inside the zone from the server (`/api/addresses/suggest`), so the main
  flow works without external services, and e2e does not touch the network.
- Sign-in and registration show server errors on the fields.

### New screens (design-agent, approved by the owner before layout)

An "Order delivery" button on home; store selection; address entry with suggestions and an "outside the zone" error;
a summary (store, address, price, tax, ETA) with "Confirm". Both themes, all states (loading, empty, error).
After "Confirm", the home screen with the new order in "Awaiting payment" and the usual payment.

### Order of work

1. Backend foundation: compose, database, migrations, seeds, `/api/health`, forwarding from Next, test infrastructure.
2. Sign-in and sessions 🔒 → 3. Profile and cards 🔒 → 4. Stores, orders, price, zone, statuses →
5. Payment and promo 🔒 → 6. History (cursor), notifications, tracking.
7. The frontend moves to the API module by module; the mocks are removed in the last task of a module.
8. design-agent draws "Order delivery" in parallel with 1–6; layout comes after approval.
9. e2e and an end-to-end scenario: registration → order a delivery → payment → flight → delivered → history → notification.
10. Documents: ADR 0002 (backend and forwarding), CLAUDE.md (`backend/` structure, checks), README with launch
    and a diagram, the roadmap (remove GitHub Actions from M1).

### Checks

- Backend: `uv run pytest` on a real PostgreSQL; each test is isolated. Required: sign-in and sessions, other users' objects
  → 404, price and zone, deriving the status from time (controllable clock), double payment, an expired promo, no card
  number or CVV in requests and the database.
- Frontend: `npm run lint`, `npm run build`, `npm run test:e2e`. e2e starts the API and Next itself; there is no Mapbox token in e2e
  (the map is a placeholder, addresses are a server list), no network; each test registers its own user or uses the
  demo read-only. The existing M1 tests are ported to the API; screenshots in `test-results/screens/` are not references
  in the repository but snapshots for comparison with the mockups, and they may change.
- Parallel worktrees: each copy has its own API and Next ports and its own database (name from a path hash, like the Playwright port now).

## Left to the implementer

The exact zone polygon; the tracking-number format for new orders; the structure of routers and services inside `backend/app`;
how exactly to isolate tests (transactions or schema re-creation); the choice of Mapbox Search Box or Geocoding v6;
the form of the cache reset in `useApi`; how much seed data beyond what the M1 screens need.
