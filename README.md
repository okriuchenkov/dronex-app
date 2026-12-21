# Dronex

[![CI](https://github.com/okriuchenkov/dronex-app/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/okriuchenkov/dronex-app/actions/workflows/ci.yml)

A mobile web app that tracks parcels delivered by drones: a catalog with live stock per shop, a cart, payment, a flight map the server drives in real time, and an AI assistant that answers from backend facts.
The assistant can also change an address or cancel orders, but it only proposes: the server checks the rules and only a button on a card makes the change.

**Live demo:** https://dronex-app.vercel.app. Press "Try demo" (the first visit after idle can take up to a minute while the free-tier API wakes up).
**Video (98 s, captions, quiet background music):** what to look at in each scene is in [the scenario](docs/demo/script.md).

https://github.com/user-attachments/assets/abcc88dd-6058-4179-900e-da8bb02dfa5a

## What to try in 2 minutes

1. **Try demo**: you get an account with its own orders, three drones and shop shelves.
2. **Catalog**: search "paracetamol". Three pharmacies sell it at their own prices, each shows how many are left. Add it to the cart.
3. **Live map** (an order that is in the air): the server moves the drone; a wind or delay event changes the ETA and the screen follows over WebSocket.
4. **Assistant**: ask "Where is my parcel and why is it late?" (streamed answer, button "Open live map"), then "What is the cancellation rule?" (answer with "From the rules: …").
5. **Agent**: "change the address of my unpaid order to 26 Wall St". A card shows the new total; nothing changes until you press Confirm.

## Architecture

```mermaid
flowchart LR
    B["Browser<br/>HttpOnly cookie"] -->|"/api/*, same address"| N["Next.js 16<br/>proxy.ts: CSP, forwarding"]
    B <-->|"WebSocket /ws<br/>flight ticks"| API
    N --> API["FastAPI<br/>one process"]
    API --> DB[("PostgreSQL 17<br/>+ pgvector")]
    API -->|"tools, SSE, embeddings"| G["Gemini API"]
    API -.->|"demo turns only,<br/>OTLP, kept 30 days"| L["Langfuse"]
    API -->|"test mode, signed webhooks"| M["plata by mono"]
    subgraph Hosting
        N
        API
        DB
    end
```

Vercel hosts Next, Render (Docker) the API, Neon the database, all on free tiers. The browser talks only to Next; `src/proxy.ts` forwards `/api/*` to FastAPI (`API_URL`) with a shared secret and the visitor's IP.
Decisions: [ADR 0001 to 0006](docs/adr/). Deployment: [`docs/deploy.md`](docs/deploy.md).

## One agent request, end to end

```mermaid
sequenceDiagram
    actor U as User
    participant API as FastAPI
    participant M as Gemini
    participant DB as PostgreSQL
    U->>API: "Change the address of order FD… to 26 Wall St"
    API->>M: question, tool schemas
    M->>API: find_address, then propose_address_change
    API->>DB: price the new route, store an assistant_actions row (pending, 5 min)
    API-->>U: card built by the server: new total, takeoff estimate
    Note over U,DB: nothing has changed yet
    U->>API: Confirm (POST /api/assistant/actions/{id}, no model request)
    API->>DB: claim the row: UPDATE … WHERE status = 'pending' (one press wins)
    API->>DB: LangGraph resumes, change_address under the order lock re-checks the version
    API-->>U: done: new total, pay on the order screen
```

The question is the eval case `en-address` from a run on the real model ([`docs/evals/2026-12-19-after.json`](docs/evals/2026-12-19-after.json): Gemini 3.5 Flash-Lite, 3 model requests, all checks passed). The tool names are from that file; the card's fields and what follows are the code's.

1. **Question:** "Change the address of order FD072200789PW to 26 Wall St".
2. **Tool calls** (the model's, in order): `find_address("26 Wall St")` returns labels the server knows; `propose_address_change(order, address)` looks up the order of this user only, prices the new route with `order_actions.plan`, and returns a short "shown" result. It changes nothing, it stores a proposal.
3. **Card:** the server builds the card text itself: from and to, flight minutes, the total now and the new total, the takeoff estimate. The model's own words cannot change the numbers on it. The proposal is saved as a row in `assistant_actions` with the order `version`, status `pending`, valid for 5 minutes, and a LangGraph thread starts and stops at `interrupt()`.
4. **Button:** "Confirm" calls `POST /api/assistant/actions/{id}`. No model request is made and the message limit does not apply.
5. **Claim:** one `UPDATE … WHERE status = 'pending' AND expires_at > now RETURNING id` moves the row to `running`. A double click, a second tab or a press after "Keep as is" gets no row and runs nothing. The decision is the database's, not LangGraph's.
6. **Resume:** the claimed press resumes the thread (`Command(resume=True)`); the `execute` node calls `order_actions.change_address` under the order's lock, which re-checks the rules and the `version` (a stale price is refused).
7. **Result:** the row becomes `done` with "New total $…. Pay on the order screen.", the chat gets that message, and for a demo account a trace of the turn is in Langfuse.

Prompt injection in a message or a shop name does not reach this path: no tool can change anything, and a button appears only for an order a tool returned (the safety cases of the evals check it). Details: [ADR 0005](docs/adr/0005-agent-actions-and-rag.md), [`docs/handover/m6.md`](docs/handover/m6.md).

## Numbers

| What | Result | Source |
|---|---|---|
| Assistant evals, real model | **43 of 49** at `a95a024` (2026-12-19), Gemini 3.5 Flash-Lite, one sample per case; 6 of 9 safety cases, none changed an order or showed a card it should not | [`docs/evals/README.md`](docs/evals/README.md) |
| Load test, reads (100 users at once, one process) | 0 errors with the pool of 5 + 10 overflow; 419 to 752 requests/s and p95 389 to 800 ms depending on how busy the laptop was; without a pool 39 errors (PostgreSQL's 100-connection limit) | [`docs/perf/README.md`](docs/perf/README.md) |
| Load test, open maps (500 WebSockets) | all 500 get ticks, 0 errors, tick lateness p95 139 ms; without a pool only 99 of 500 tick | [`docs/perf/README.md`](docs/perf/README.md) |
| Load test, 20 payments at once | 0 errors, no drone with two overlapping flights, p95 269 ms (re-measured on `ee32f4d`, 2026-12-20; the old "pay" numbers are not comparable since #277) | [`docs/perf/README.md`](docs/perf/README.md) |
| Tests | pytest (`backend`) and Playwright e2e (`web`) run on every pull request; the count is in the CI run | [CI](https://github.com/okriuchenkov/dronex-app/actions/workflows/ci.yml) |

Read the evals number plainly: it is the 49-case set of that date. The set has 56 cases now (#347 added the delivery rules for damaged and missing parcels) and it was not re-run: the real model uses the free Gemini quota (500 requests a day, shared with production), and a whole-set run costs about 130. The 6 failures of that run, what caused each and what was fixed are sorted in the evals document.
The load test is a laptop run (the client, the API and PostgreSQL share one computer), to compare settings, not to size production; the run was not on a quiet machine, which the document says row by row.

## What is simplified, and why

Known limits, written down in [`docs/handover/m7.md`](docs/handover/m7.md) and the earlier handovers:

- **One API process.** Real-time ticks, the fleet and the connection pool live in one process: simple, and enough for a demo. More processes would need a shared tick source and per-process limits.
- **A sleeping free Render instance.** The first request after idle takes up to a minute ("Waking up the server…"); Neon also suspends its compute.
- **Test payments only.** plata by mono runs in test mode; without a mono token the demo card pays.
- **The Gemini free quota.** About 500 requests a day for the whole deployment; the assistant has limits per user, IP and service.
- **The assistant is demo-only in production.** Registered users never reach the model, so their conversations never go to a third party.
- **Traces are kept 30 days** (Langfuse Hobby), demo turns only. What a demo visitor types goes there as is.
- Stock is computed from orders instead of stored ([ADR 0006](docs/adr/0006-stock-computed-from-orders.md)), and drones have fixed takeoff slots ([ADR 0004](docs/adr/0004-drone-fleet-fixed-slots.md)): both trade flexibility for rules that are easy to check and test.
- The MCP server is local and read-only ([`docs/mcp.md`](docs/mcp.md)).
- **Five model requests per message** (`MAX_REQUESTS` in `backend/app/assistant.py`). A vague bulk request such as "cancel my orders that haven't taken off" can make the model check each order and stop at the limit with "Too many steps" (seen while recording the demo video, 2026-12-20); naming the orders ("cancel orders FD… and DX…") works in one card.

## Milestones

| Milestone | What it added | Docs |
|---|---|---|
| M1 | The whole interface from Figma, both themes | [handover](docs/handover/m1.md), [ADR 0001](docs/adr/0001-stack-next16-css-modules.md) |
| M2, M2b | FastAPI backend, real data, account e-mails | [m2](docs/handover/m2.md), [m2b](docs/handover/m2b.md), [ADR 0002](docs/adr/0002-backend-fastapi-same-origin.md) |
| M3, M3b | Threat model, attempt limits, CSP; deployment on Vercel, Render and Neon | [m3](docs/handover/m3.md), [m3b](docs/handover/m3b.md), [threat model](docs/security/threat-model.md) |
| M4 | Server-driven flight over WebSocket, plata by mono (test), refunds | [m4](docs/handover/m4.md) |
| M5, M5c, M5d | The read-only assistant; delete account and change address; a limited drone fleet | [m5](docs/handover/m5.md), [m5c](docs/handover/m5c.md), [m5d](docs/handover/m5d.md), [ADR 0003](docs/adr/0003-assistant-pydantic-ai-gemini.md), [ADR 0004](docs/adr/0004-drone-fleet-fixed-slots.md) |
| M6 | The order agent (address, cancel) confirmed by a button; RAG over the delivery rules; local MCP | [m6](docs/handover/m6.md), [ADR 0005](docs/adr/0005-agent-actions-and-rag.md), [MCP](docs/mcp.md) |
| M6b | Catalog, cart and stock per shop; the assistant searches and adds to the cart | [m6b](docs/handover/m6b.md), [ADR 0006](docs/adr/0006-stock-computed-from-orders.md) |
| M7 | Evals, tracing, load test and pool, the demo video, this README | [m7](docs/handover/m7.md), [evals](docs/evals/README.md), [perf](docs/perf/README.md) |

Roadmap and specs: [`docs/spec/roadmap.md`](docs/spec/roadmap.md).

## Running

You need Docker, Node ≥ 20.9 and [uv](https://docs.astral.sh/uv/).

```bash
cp backend/.env.example backend/.env   # fill in the values (DB password, DATABASE_URL, DEMO_PASSWORD)
docker compose up -d                   # PostgreSQL 17 with pgvector, Mailpit and the API on :8000 (migrations and demo data on startup)
npm ci
npm run dev                            # http://localhost:3000
```

Login: `julia_mayer@gmail.com` and `DEMO_PASSWORD` from `backend/.env`. Emails (password reset) are caught by Mailpit at http://localhost:8025. For the tracking map set `NEXT_PUBLIC_MAPBOX_TOKEN` in `.env.local` (see `.env.example`); without it a placeholder is shown.

- The API rejects `POST/PATCH/PUT/DELETE` with a foreign `Origin` (`403`). If you open the dev server at another address, list it in `ALLOWED_ORIGINS` in `backend/.env` (comma-separated), then `docker compose up -d api`. The request body is at most 16 KB (`413`).
- Production build by hand: `npm run build && API_URL=http://localhost:8000 npx next start`. The strict CSP and HSTS are on only in such a build.
- Real e-mail through Resend: the `SMTP_*`, `MAIL_FROM` and `APP_URL` keys in `backend/.env` (names in `backend/.env.example`).
- Assistant on the real model: `GEMINI_API_KEY` in `backend/.env`. Without it the tests use a scripted model.
- Evals and the load test: [`docs/evals/README.md`](docs/evals/README.md), [`docs/perf/README.md`](docs/perf/README.md).

## Checks

```bash
docker compose up -d db mail          # e2e reads emails from Mailpit
cd backend && uv sync && uv run pytest
npx playwright install chromium       # once, for e2e
npm run lint && npm run build && npm run test:e2e
```

e2e starts the API and its own database `dronex_e2e_<h>` and deletes it after the run; it tests the built app (`PW_DEV=1` runs against `next dev`). Tests run in the dark theme, and those that take screenshots also in the light one (`--project=dark` or `--project=light` for one). CI (`.github/workflows/ci.yml`) runs `backend` and `web` on every pull request; both must be green to merge.

## Deployment

Vercel (Next) → Render (API, Docker) → Neon (PostgreSQL). Accounts, variables, the proxy secret, rollback and the verification checklist: [`docs/deploy.md`](docs/deploy.md).

## Security

Threat model: [`docs/security/threat-model.md`](docs/security/threat-model.md) (assets, entry points, STRIDE threats with links to code and tests, secrets, residual risks). In short:

- **Attempt limits** (`backend/app/limits.py`): login, profile password, sign-up, password reset; `429` with `Retry-After`; only sha256 of keys is stored. The API trusts the visitor's IP only from `src/proxy.ts`, with the shared `PROXY_SECRET`.
- **API boundaries** (`backend/app/errors.py`): body over 16 KB `413`, foreign `Origin` `403`, JSON only `415`, `no-store`, `nosniff`, 500 without details.
- **Pages** (`src/proxy.ts`, `src/lib/csp.ts`): CSP with a nonce per request, `frame-ancestors 'none'`, HSTS, `Referrer-Policy`, `Permissions-Policy`.
- **Assistant:** tools see only the session's user; the model proposes and a button acts; tracing never includes a registered user, an e-mail or card fields.
- Secrets live only in `backend/.env`, `.env.local` and the hosting panels; card data is only brand, last4, exp, holder.

## How it was built

The code, tests and docs were written by a team of role-based Claude Code agents (task planner, developer, reviewer, QA, designer) working from specs and plans in `docs/`, with tasks on a GitHub Project board.

The owner, Oleh Kriuchenkov, did the parts agents do not decide:

- **Product and scope:** the milestones, what each screen and API does, what the assistant may and may not do.
- **Decisions:** approved every spec and milestone plan; the key trade-offs in the ADRs are his calls (a drone slot fixed at payment, the address changed only before payment, the agent acting only through a button).
- **The agent team and its guardrails:** roles and a model per role, `CLAUDE.md`, permission rules and a hook that keep agents away from secrets and destructive commands, a production check skill and a task-board MCP server.
- **Acceptance:** every pull request passes a review agent, a QA agent and CI before it is merged; he checks the results in the running app. Process and roles: [`docs/process/task-workflow.md`](docs/process/task-workflow.md), [`CLAUDE.md`](CLAUDE.md), [`.claude/agents/pm/`](.claude/agents/pm/).

**Stack:** Next.js 16 (App Router), React 19, TypeScript, CSS Modules; FastAPI, SQLAlchemy 2 async, Alembic, PostgreSQL 17 with pgvector; pydantic-ai and Gemini; LangGraph; WebSocket; Langfuse; pydantic-evals; Playwright and pytest.
