# ADR 0002: FastAPI + PostgreSQL, same-origin through Next rewrites

Date: 2026-12-15. Status: accepted.

## Context

After M1 the interface lived on mocks in browser memory. M2 provides a real backend: users, orders, cards,
notifications. We had to choose the stack, the way the browser talks to the API and the way to store the session.

## Decision

- **Backend** — `backend/`: FastAPI, Pydantic 2, SQLAlchemy 2 async + asyncpg, Alembic, Python 3.13, dependencies through `uv`.
  The database is PostgreSQL 17 in `docker compose` (`db`, `api`). Tests — pytest (+ pytest-asyncio, httpx).
- **Same-origin.** The browser uses the same address `/api/*`; `rewrites` in `next.config.js` forward it
  to `API_URL` (`http://localhost:8000` by default). No CORS, no cross-domain cookies.
- **Session** — a token in the HttpOnly cookie `dronex_session` (SameSite=Lax); only its hash is stored in the database; passwords — argon2.
  The browser knows nothing about the session (no `localStorage`, no JS access).
- **Frontend types** are generated from the FastAPI OpenAPI (`npm run gen:api` → `src/api/schema.d.ts`), so the front and the back do not drift apart silently.
- **The server is the only source of truth:** the price, the zone, the delivery time and the order status are computed by the backend.
  The status is not stored but derived from `paid_at + duration_s`.
- **Cards:** only `brand`, `last4`, `exp`, `holder`; the full number and CVV never reach the server.
- **Tests on a real backend, no mocks.** pytest works with the database `dronex_test_<h>`, Playwright e2e starts the API itself
  and the database `dronex_e2e_<h>` (`<h>` is a hash of the repository copy's path), and teardown deletes it. This way parallel worktrees
  share neither a database nor a port. A worktree takes its settings from `backend/.env` of the main copy (`app/envfile.py`).
- ~~**No GitHub Actions** (owner's decision 2026-12-15): all checks are run locally before a PR.~~ **Replaced on 2026-12-17:** GitHub Actions run `backend` and `web` checks on every PR (`.github/workflows/ci.yml`), because the repository is public and standard runners are free. Local checks before a PR stay.

## Rejected options

- Browser → FastAPI directly: CORS and cookies between domains are a frequent source of session errors.
- A separate backend repository: two repositories to browse, cross-cutting tasks are harder.
- Mocks in e2e: they do not catch contract drift; a real backend on a separate database costs only a little more.
- JWT in `localStorage`: reachable by XSS; an HttpOnly cookie is more reliable and simpler for SSR/rewrites.

## Consequences

- Running needs Docker (the database) and `backend/.env` (only `backend/.env.example` is in the repository).
- Test databases of deleted worktrees pile up (pytest does not clean them) — delete them by hand from time to time.
- The rest (rate limiting, CSP, password reset by email, Stripe, WebSocket) — M3/M4; the debt list — `docs/handover/m2.md`.
