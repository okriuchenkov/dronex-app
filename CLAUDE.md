# Dronex — drone parcel delivery tracking

A mobile web app: sign-up and login, parcel tracking by number, delivery payment, a live drone flight map,
a profile with bank cards, notifications, promos. Dark and light themes.
Screens and tokens — `docs/design/README.md`, mockups of every screen — `docs/design/screens/*.png`.

## Stack (current state)

- Next.js **16** (App Router only: `src/app/<route>/page.tsx` → screen from `src/components/<Name>Page/`), React 19, TypeScript 5.9.
- Styles — **CSS Modules**: `<Name>.module.css` next to `<Name>.tsx`. No CSS-in-JS and no Tailwind. Font — `next/font/local` in `src/app/layout.tsx`.
- Mobile version only (375 px; on a wide screen — a column up to 430 px centered).
- Backend — `backend/`: FastAPI, SQLAlchemy 2 async + asyncpg, Alembic, Pydantic 2, Python 3.13, `uv`; PostgreSQL 17 in `docker compose`.
  The browser uses the same address `/api/*`; `src/proxy.ts` forwards it to FastAPI with the proxy secret and the visitor's IP (`API_URL`, `http://localhost:8000` by default, and `PROXY_SECRET` are read at runtime); the session is an HttpOnly cookie. All screens run on the API, no mocks.
- `backend/` structure: `app/routers/` (endpoints), `app/models.py`, `app/seed.py` (demo data), `app/clock.py` (time), `app/envfile.py` (finding `backend/.env` in a worktree), `app/errors.py` (errors and API boundaries: 413, Origin, headers), `app/limits.py` (attempt limits, `client_ip`), `app/cleanup.py` (cleanup of old records on startup), `app/demo.py` ("Try demo": a demo account per visitor), `app/flight.py` (flight plan and state), `app/fleet.py` (the drone fleet: a drone and a fixed takeoff slot at payment, breakdown before takeoff), `app/stock.py` (M6b stock: `HOLD`, the holding rule, what is left on a shelf row, shelf locks in id order), `app/catalog.py` (product search and a product's offers on the user's shelves), `app/cart.py` (the cart of one shop, the cart lock on the user row, `add`), `app/order_actions.py` (order actions shared by routers and, later, the M6 agent: `own`, `plan`, `change_address`), `app/payments.py` + `app/mono.py` (plata by mono payment: invoices, signed webhooks, reconciliation, refund), `app/realtime.py` (WebSocket `/ws`: pass, tick broadcast), `app/assistant.py` (the M5 assistant: pydantic-ai agent, streaming, reply check) + `app/assistant_tools.py` (tools: read-only, `search_rules`, and the M6 proposals that only store a card) + `app/assistant_fake.py` (the scripted offline model, `ASSISTANT_MODEL=test`) + `app/routers/assistant.py` (SSE chat, history, limits, retries, the card's button), `app/routers/catalog.py` (`/api/products`), `app/routers/cart.py` (`/api/cart`, the demo "another buyer"), `app/assistant_actions.py` (M6 actions: the `assistant_actions` claim, the LangGraph confirm flow and its checkpointer), `app/rules/` (delivery rules text, pgvector index and hybrid search, `python -m app.rules`), `app/mcp_server.py` (local read-only MCP server, `docs/mcp.md`), `backend/evals/` (M7 evals of the assistant: `python -m evals.run`, `docs/evals/`), `backend/loadtest/` (M7 load test: `python -m loadtest.run`, `docs/perf/`), `app/tracing.py` (M7 Langfuse tracing of demo turns over OpenTelemetry; off without `LANGFUSE_*` keys), `start-prod.sh` (production start: migrations, catalog, uvicorn), `migrations/` — Alembic, `tests/` — pytest.
- Frontend: `src/proxy.ts` (Next 16, formerly middleware) — CSP with a nonce and page headers; the CSP itself is in `src/lib/csp.ts`. Threat model — `docs/security/threat-model.md`.
- Checks (local before a PR; CI `ci.yml` runs `backend` and `web` on every PR and both must be green to merge): `docker compose up -d db mail && cd backend && uv run pytest` (`mail` is Mailpit, also needed for e2e; agents call `uv` as `~/.local/bin/uv`); `npm run lint`, `npm run build`, `npm run test:e2e` (Playwright, 375 px, against a real backend; screenshots — `test-results/screens/`).
- Stack decisions — in `docs/adr/` (`0001-stack-next16-css-modules.md`, `0002-backend-fastapi-same-origin.md`, `0003-assistant-pydantic-ai-gemini.md`, `0004-drone-fleet-fixed-slots.md`, `0005-agent-actions-and-rag.md`, `0006-stock-computed-from-orders.md`). Running — `README.md`, deployment — `docs/deploy.md`, milestone state — `docs/handover/m7.md` (previous — `m6b.md`).

## Workflow

1. **Brainstorm → Spec**: clarify requirements (skill `brainstorming`), write the spec in `docs/spec/`.
2. **Plan**: a milestone plan in `docs/plans/` (skill `writing-plans`), with tasks `### Task …`.
3. **Tracking**: tasks are kept in GitHub Projects — process and roles in `docs/process/task-workflow.md`,
   agents `.claude/agents/pm/` (task-planner, design-agent, dev-agent, review-agent, qa-agent), statuses — the `board` MCP server (`board_next`, `board_show`, `board_move`; `.mcp.json`), from the shell — `node .claude/helpers/board.mjs`.
4. **Coordinator** — the main session: talks to the owner, launches agents, publishes design-agent mockups, merges PRs itself after review and QA without asking the owner (owner's decision 2026-12-15).
5. **Agent models**: dev/review/qa/design — Sonnet, task-planner — Haiku (`model:` in frontmatter).
   Tasks marked 🔒 (authorization, payments, card and profile data) and milestone plans — the coordinator launches with `model: opus`.

## Rules

- Do not hardcode secrets. Only `.env.local` and `backend/.env`; `.env.example` goes into the repository. Do not copy, read or print `.env*` files.
- Payments — only in the provider's test mode, until the owner explicitly says otherwise. Do not store card data on the client or the server (only brand, last4, exp, holder).
- Code — in `src/`, tests — in `tests/`, documentation — in `docs/`. Do not put working files in the root.
- Colors and font — only from `docs/design/README.md`; every screen — in both themes.
- Repository text — docs, code comments, commit messages, PR descriptions and issue texts — is in English. Talk to the owner in Russian.
- A PreToolUse hook (.claude/helpers/guard.mjs) blocks reading .env* files (except .env.example) and docker compose for every agent.
