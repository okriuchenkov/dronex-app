# Dronex

[![CI](https://github.com/okriuchenkov/dronex-app/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/okriuchenkov/dronex-app/actions/workflows/ci.yml)

Mobile web app for tracking parcels delivered by drones: sign-up and login, a catalog of products in several shops with a cart and live stock, tracking by number, payment, a live drone flight map, an AI delivery assistant, a profile with bank cards, notifications and promos, in dark and light themes.

**Live demo:** https://dronex-app.vercel.app. Press the "Try demo" button (the first visit after idle can take up to a minute while the free-tier API wakes up).

**Stack:** Next.js 16 (App Router) + React 19 + TypeScript, CSS Modules; FastAPI + SQLAlchemy 2 async + Alembic + PostgreSQL 17 (pgvector); WebSocket for real-time tracking; pydantic-ai + Gemini for the assistant (tool calling, structured output, SSE streaming); LangGraph for actions confirmed by a button; RAG over the delivery rules (Gemini embeddings, pgvector, hybrid search); a local read-only MCP server; Playwright e2e and pytest.

**How it is built:** by a team of role-based Claude Code agents (task planner, developer, reviewer, QA, designer) working from specs and plans kept in `docs/`, with tasks tracked on a GitHub Project board.

- Roadmap and specs: [`docs/spec/roadmap.md`](docs/spec/roadmap.md)
- Agent workflow and roles: [`docs/process/task-workflow.md`](docs/process/task-workflow.md), [`CLAUDE.md`](CLAUDE.md), [`.claude/agents/pm/`](.claude/agents/pm/)
- Threat model: [`docs/security/threat-model.md`](docs/security/threat-model.md)

**Payments and real-time (M4).** Delivery is paid through plata by mono in **test mode** (the mono page, signed webhooks,
cancellation before takeoff with a refund, transaction history; the test card is any number that passes the Luhn check, for example
`4242 4242 4242 4242`; without `MONO_TOKEN` payment by the demo card remains). The drone flight is driven by the server: position, stages and ETA with events
(wind, delays) arrive over WebSocket. Summary — [`docs/handover/m4.md`](docs/handover/m4.md).

**AI delivery assistant (M5).** In the demo, open the assistant and ask "Where is my parcel and why is it late?". The answer streams in,
built from the backend's facts: the model calls read-only tools (orders, tracking, payments, promos, the cancellation window) that see
only the session's user, and it never computes an ETA itself. A button ("Open live map", "Open order") appears only for an order a tool
returned. Gemini Flash-Lite on the free tier, demo accounts only in production, limits per user, IP and service; tests run on a scripted
model without the network. Decision — [ADR 0003](docs/adr/0003-assistant-pydantic-ai-gemini.md), the real-model check —
[`docs/handover/m5.md`](docs/handover/m5.md).

**Account and address (M5c).** A registered user can delete the account for good (password check, refused while a payment or a drone is
on the move; the demo account cannot). The address of an unpaid order can be changed: the server prices it again, and a tab that still shows
the old price cannot pay it (the order `version`). Summary — [`docs/handover/m5c.md`](docs/handover/m5c.md).

**Drone fleet (M5d).** Drones are a limited resource: registered users share a fleet of 5, each demo account has its own 3, two of them
already in the air. At payment the server locks the fleet, picks the drone that can leave earliest and fixes the takeoff time; no other
order moves it later. When all drones are busy the order waits, the screens show the drone's name and the takeoff time, and the order can
be cancelled with a full refund until takeoff. In the demo, "Simulate a breakdown" breaks the order's drone before takeoff and moves the
order to the next free slot. Decision — [ADR 0004](docs/adr/0004-drone-fleet-fixed-slots.md), summary —
[`docs/handover/m5d.md`](docs/handover/m5d.md).

**Order agent and delivery rules (M6).** The assistant can change the address of an unpaid order and cancel paid orders before takeoff,
several at once. The model only proposes: the server checks the rules and shows a card with its own text (the new total, the refund),
and only the card's button changes anything; "yes" in the chat does not. One database claim makes a double click run once; LangGraph
keeps the flow between the card and the button. Questions about the delivery rules are answered from their text (Gemini embeddings in
pgvector plus full text, at most 3 sections), with "From the rules: …" under the answer. A local MCP server lets a developer's Claude
read one user's orders. Try it in the demo: "change the address of my unpaid order to 26 Wall St". Decision —
[ADR 0005](docs/adr/0005-agent-actions-and-rag.md), the real-model and production check — [`docs/handover/m6.md`](docs/handover/m6.md),
MCP — [`docs/mcp.md`](docs/mcp.md).

**Catalog, cart and stock (M6b).** Search 42 products ("paracetamol" is sold by three pharmacies at their own prices), see how
many are left in each shop, fill a cart of one shop and check out. Checkout locks the shelf rows in id order and takes every line or
nothing, so of two buyers of the last pack exactly one gets it and the other gets a refusal that names the product; an unpaid order
holds its goods for 15 minutes, and Pay re-arms the hold. Stock is computed from orders: nothing stores "free", so a cancel or an expired
hold gives goods back with no release step. Each demo account has its own shelves and a "Simulate: another buyer takes the last ones"
button that shows the refusal live. The assistant searches stock and adds to the cart only after the card's button; it never checks out
or pays. Decision — [ADR 0006](docs/adr/0006-stock-computed-from-orders.md), summary and the production check —
[`docs/handover/m6b.md`](docs/handover/m6b.md).

```
Browser ──/api/*──▶ Next.js (proxy.ts) ──▶ FastAPI ──▶ PostgreSQL
 (same address,        :3000                 :8000        :5432
  HttpOnly cookie)                             │
                                               └──tools, SSE──▶ Gemini API (assistant, rules embeddings)
```

The browser talks only to Next; `src/proxy.ts` forwards `/api/*` to FastAPI (`API_URL`, `http://localhost:8000` by default).
Decision — `docs/adr/0002-backend-fastapi-same-origin.md`, details and limitations — `docs/handover/m2.md`.

## Running

You need Docker, Node ≥ 20.9 and [uv](https://docs.astral.sh/uv/).

```bash
cp backend/.env.example backend/.env   # fill in the values (DB password, DATABASE_URL, DEMO_PASSWORD)
docker compose up -d                   # PostgreSQL 17 with pgvector, Mailpit and the API on :8000 (migrations and demo data on startup)
npm ci
npm run dev                            # http://localhost:3000
```

Login: `julia_mayer@gmail.com` and `DEMO_PASSWORD` from `backend/.env`. Emails (password reset) are caught by Mailpit: the mailbox is at http://localhost:8025. For the tracking map set `NEXT_PUBLIC_MAPBOX_TOKEN` in `.env.local` (see `.env.example`); without it a placeholder is shown.

The API rejects state-changing requests (`POST/PATCH/PUT/DELETE`) with a foreign `Origin` header (`403 Forbidden origin`). Its own origin comes from `APP_URL` (`http://localhost:3000` by default). If the dev server is opened at an address other than `APP_URL` (another port, a network address, a phone), login and any changes will get 403. In that case list all addresses, comma-separated, in `ALLOWED_ORIGINS` in `backend/.env`: `ALLOWED_ORIGINS=http://localhost:3000,http://192.168.1.10:3000`, then run `docker compose up -d api`. The request body is at most 16 KB (`413`).

After upgrading to M3, restart the API: `docker compose up -d api`. On startup migration `0003` (the `attempts` table) is applied, and uvicorn starts with `--no-proxy-headers`.

Manual check of the production build: `src/proxy.ts` reads `API_URL` (and `PROXY_SECRET`, if the API has one) at runtime, so set them at startup: `npm run build && API_URL=http://localhost:8000 npx next start` (on :3000 instead of `npm run dev`; add another `-p` port to `ALLOWED_ORIGINS`). The strict CSP (without `'unsafe-eval'`) and HSTS are enabled only in such a build.

## Deployment

Demo: https://dronex-app.vercel.app — the "Try demo" button; the first visit after idle takes up to a minute.

Vercel (Next) → Render (API, Docker) → Neon (PostgreSQL), free tiers: the API sleeps without requests, the first visit
after a pause takes up to a minute (the "Waking up the server…" screen). Visitors sign in with the "Try demo" button. Accounts, variables,
the proxy secret, rollback and the verification checklist — [`docs/deploy.md`](docs/deploy.md).

## Checks (locally before a PR)

```bash
docker compose up -d db mail          # e2e reads emails from Mailpit
cd backend && uv sync && uv run pytest
npx playwright install chromium       # once, for e2e
npm run lint && npm run build && npm run test:e2e
```

e2e starts the API and a separate database `dronex_e2e_<h>` itself and deletes it after the run. It builds the app and tests the built one (`next start`); `PW_DEV=1 npm run test:e2e` runs against `next dev` instead, for debugging. Every test runs in the dark theme; tests tagged `@screens` (the ones that call `shot(...)`) also run in the light one. One theme only: `npm run test:e2e -- --project=dark` (or `--project=light`). CI (`.github/workflows/ci.yml`) runs the same checks on every pull request: `backend` (pytest) and `web` (lint, build, e2e).

### Email: Mailpit and Resend

By default emails go to Mailpit (`docker compose up -d db mail`, mailbox http://localhost:8025). To send real ones through Resend, set the keys `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS`, `MAIL_FROM`, `APP_URL` in `backend/.env` (names and an example are in `backend/.env.example`; values and the API key do not go into the repository). After editing compose, recreate the API: `docker compose up -d api`.

## Security

Threat model — [`docs/security/threat-model.md`](docs/security/threat-model.md): assets, entry points, STRIDE threats with
links to code and tests, secrets, dependency audit, residual risks. In short:

- **Attempt limits** (`backend/app/limits.py`): login, current password in the profile, sign-up, password reset. Over the limit —
  `429 Too many attempts. Try again in N minutes.` and `Retry-After`. The `attempts` table stores only sha256 of the keys. The IP is the address
  of the connection (uvicorn with `--no-proxy-headers`); `X-Forwarded-For` is not read. If the API has `PROXY_SECRET` set, requests without
  it get `403` (except `GET /api/health`), and the visitor's IP is taken from `X-Client-IP`, which `src/proxy.ts` sets.
- **API boundaries** (`backend/app/errors.py`): body over 16 KB — `413`, foreign `Origin` — `403`, JSON only — `415`,
  `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` on all responses, 500 without details.
- **Pages** (`src/proxy.ts`, `src/lib/csp.ts`): CSP with a nonce per request (in production without `'unsafe-inline'` and
  `'unsafe-eval'` for scripts), `frame-ancestors 'none'`, HSTS (production), `nosniff`, `Referrer-Policy`, `Permissions-Policy`.
- **Password reset**: link `/restore/new#token=…`; a token in the fragment does not end up in logs or `Referer`.
- **Cleanup** (`backend/app/cleanup.py`): on API startup, expired sessions, reset links and attempts older than a day are deleted.
- Deployment (Vercel + Render + Neon): step by step, with the list of variables (`DATABASE_URL`, `PROXY_SECRET`, `API_URL`, `APP_URL`, `ALLOWED_ORIGINS`, `SESSION_COOKIE_SECURE`, `RESEND_API_KEY`, `MAIL_FROM`, `NEXT_PUBLIC_MAPBOX_TOKEN`) — `docs/deploy.md`. If `RESEND_API_KEY` is set, emails go through the Resend HTTP API, otherwise via SMTP. `RESEND_API_KEY` is set only in Render, not in the local `backend/.env` (otherwise e2e would bypass Mailpit).
- Secrets live only in `backend/.env` and `.env.local` (they never reach git); card data is only brand, last4, exp, holder.

What can only be checked on a live HTTPS address (`client_ip` behind a proxy, HSTS, the `Secure` cookie, CSP with the Mapbox map,
the cleanup schedule) was handed over to the "Deployment" milestone — see [`docs/handover/m3.md`](docs/handover/m3.md); the M3b summary and the production check —
[`docs/handover/m3b.md`](docs/handover/m3b.md). mono payment and WebSocket in production (`MONO_TOKEN`, `MONO_UAH_PER_USD`, `PUBLIC_WS_URL`) — `docs/deploy.md`, M4 summary — [`docs/handover/m4.md`](docs/handover/m4.md). The assistant (`GEMINI_API_KEY`; prompt injection, data sent to the model, quota as DoS) — the threat model, section 4 "Assistant", and [`docs/handover/m5.md`](docs/handover/m5.md). The order agent (injection that leads to a card, double confirmation, an expired card, MCP on a developer's computer) — section 4 "Order agent and rules (M6)" and [`docs/handover/m6.md`](docs/handover/m6.md). The last pack, the checkout limit, demo guests' own shelves and the lock order — section 4 "Catalog, cart and stock (M6b)" and [`docs/handover/m6b.md`](docs/handover/m6b.md).
