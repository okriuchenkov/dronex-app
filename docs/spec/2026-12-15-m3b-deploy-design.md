# M3b "Deployment": a live demo by link, "Try demo", protection on real HTTPS

Status: draft, awaiting the owner's approval. Date: 2026-12-15.

## Why

Dronex is a portfolio project aimed at AI Full-Stack job openings. An employer should open a link and see the live
app in one click: orders, drone tracking on the map, profile, notifications. At the same time, real HTTPS is used to verify what could not be
verified locally in M3 (the handover is `docs/handover/m3.md`, section 6): HSTS, Secure cookie, client IP behind a
proxy, a strict CSP with the real Mapbox map.

Owner's decisions (2026-12-15): the milestone comes right after M3, before M7; the domain is a free `*.vercel.app`; the hosting is
**free, with the API sleeping** (the first visit after a pause takes up to a minute); visitors sign in via a **"Try demo"** button, each gets
their own demo account; Resend without its own domain (reset e-mails on production reach only the owner: accepted).

## Goals

1. A live address `https://<project>.vercel.app`: frontend on Vercel, API on Render (Free, Docker), PostgreSQL on Neon (Free).
2. A "Try demo" button on the sign-in screen: in one click, a personal demo account with demo data and sign-in.
3. The API is reachable only through the site: the Next proxy passes the API the visitor's real IP and a shared secret; without the secret the API on
   production answers 403. Attempt limits are counted by real IPs.
4. Server sleep does not look like a breakage: while the API wakes up, the screen shows "Waking up the server…" and the request is retried.
5. On the live address the following are confirmed: HTTPS, HSTS, `Secure` on the session cookie, CSP without violations (including the Mapbox map), limits
   by IP, rejection of direct requests to the API, "Try demo" in both themes.
6. Deployment is automatic: merging into `main` deploys the frontend (Vercel) and the API (Render); migrations are applied at API
   start. Step-by-step instructions for the owner on creating accounts and secrets.

## Non-goals

- A custom domain, sending e-mails to visitors (a domain is needed for Resend).
- Paid plans, an "alarm clock" against sleep (an external ping), CI/GitHub Actions (owner's decision: checks are local).
- Monitoring, alerts, backups beyond what Neon gives for free: M7.
- Product changes other than "Try demo" and the wake-up screen.

## Anti-goals

- Secrets in the repository, in logs, in agent output or in chat (`.env*`, hosting keys, `PROXY_SECRET`, the database URL).
- An API reachable bypassing the site with a forged IP (`X-Forwarded-For` on trust): the same hole that was closed in M3.
- Demo visitors see or change each other's data or the owner's data.
- The "Try demo" button lets one fill the database (no limit on creating demo accounts) or exhaust Neon's free 1 GB.
- An error instead of the wake-up screen on the first visit after sleep.
- An agent creates accounts, enters secrets or goes into hosting dashboards: only the owner does this.

## Constraints

- No new packages (npm/Python) and no new services other than Vercel, Render, Neon (and the already chosen Resend, Mapbox).
- Free plans: Render Free sleeps after 15 min without requests, wake-up ~1 min, no cron; Neon Free is 1 GB,
  100 CU-hours per month, no expiry. Verify the terms against the official pricing pages during setup.
- Next 16 (`src/proxy.ts` already exists for CSP), FastAPI, Python 3.13, `uv`.
- Tasks with the proxy/secret, "Try demo" and the production check are 🔒 (Opus).
- All checks (`pytest`, `lint`, `build`, `test:e2e`) are local before the PR, as before.

## Approaches

**API hosting (owner's choice: free, with sleep).** ✅ Render Free (Docker, no card, 750 h/month, enough for 24/7 of one
service). Rejected: paid Render Starter/Fly.io (~$5–7/month, no sleep), since the owner chose free; Koyeb requires a card
(a $29 hold); Railway sleeps after 5–10 min.

**Database.** ✅ Neon Free (no expiry). Rejected: Render Free Postgres, which is deleted after 30 days.

**Visitor sign-in (owner's choice).** ✅ "Try demo": a personal demo account per visitor. Rejected: a shared Julia account with the
password on screen (anyone changes the password/e-mail or locks everyone out with 5 wrong attempts); registration only (an empty
account shows nothing).

**How the API learns the IP and is protected from direct requests (one reasonable solution).** ✅ The Next proxy (`src/proxy.ts`, Vercel) itself
forwards `/api/*` to the API and adds the headers `X-Client-IP` (the visitor's IP as Vercel determines it) and `X-Proxy-Secret`
(a shared secret). The API on production (`PROXY_SECRET` set) accepts only requests with the correct secret (constant-time
comparison), otherwise `403 {"message": "Forbidden", "field": null}`; the client IP is `X-Client-IP` of such a request. Without `PROXY_SECRET`
(locally, e2e) it is as now: the connection IP, headers ignored. Rejected: trusting `X-Forwarded-For` from Vercel (a request
straight to Render forges it); the browser calling the API directly (we lose "one address" and need CORS and `SameSite=None`).

## How it works

### Proxy and secret

- `src/proxy.ts`: for `/api/*`, rewrite the request to `${API_URL}/api/*` and add `X-Client-IP` and `X-Proxy-Secret`;
  headers with these names from the client are removed/overwritten. The rewrite in `next.config.js` is removed (one place).
  In the `proxy.ts` matcher, a separate entry for `/api/:path*` (without the prefetch exclusion).
- **First verify on Vercel** that headers added in `proxy.ts` on a rewrite to an external address reach the API
  (there are reports that they do not always). Fallback: a rewrite in `vercel.json` with a secret header from an environment variable;
  the IP from `x-real-ip`, which Vercel sets itself, **only** for requests with the correct secret; locally the rewrite stays in
  `next.config.js`. *(coordinator's decision during spec review)*
  `API_URL` and `PROXY_SECRET` are Next server environment variables (not `NEXT_PUBLIC_*`), and the secret does not end up in client JS.
- Where Next gets the IP on Vercel: per the Vercel/Next 16 documentation (a header that Vercel sets itself and overwrites on the
  client); locally (`next dev`) the connection IP or `127.0.0.1`. The implementer decides, verified on production.
- API: `limits.client_ip(request)` is `X-Client-IP` if the request passed the secret check, otherwise `request.client.host`.
  The secret check is in the ASGI middleware `_Boundaries` (`app/errors.py`), before the other checks. `GET /api/health` (new,
  no DB, response `{"ok": true}`) is **without a secret**: Render's health check calls it. *(coordinator's decision)*
- uvicorn on Render uses `--no-proxy-headers` as now (Render's headers are not needed: the IP comes from Next with the secret).
- Tests: without the secret on production, 403; with a wrong one, 403; with the correct one, the IP from `X-Client-IP` goes into the limits; without
  `PROXY_SECRET`, the M3 behavior (a forged `X-Client-IP` is ignored).

### "Try demo"

- `POST /api/auth/demo` (no body): creates a user `demo-<uuid>@demo.dronex.invalid` (the `.invalid` domain means e-mails
  go nowhere), named "Julia Mayer" (as in the mockups), with a random password that is never stored in plain text;
  fills it with demo data (like `seed` for Julia: cards, orders: 1 unpaid, 2 in flight, 3 delivered, a history
  of 18, notifications); `tracking_number` of the demo orders is generated unique (`unique=True` in the model); starts a session;
  the response is like sign-in (`{email, name}`, `201`).
- The filling logic is shared with `app/seed.py` (a function "fill the user with demo data"); Julia's `seed` itself remains.
- A flag `User.is_demo` (migration `0004`). A demo user cannot change the e-mail or password (they do not know the password, so `PATCH
  /api/me` with `currentPassword` will not pass anyway; a password reset to `.invalid` sends no e-mail), so separate prohibitions are not
  needed, but there is a test for it.
- Limits: `demo` by IP is 5 per hour; IPv6 is counted by the `/64` network (and for all IP limits, otherwise one VPS bypasses them
  by changing the address); the overall ceiling is 300 demo accounts per day for the whole service (on a surge, `429` for everyone). The
  `rate_limit_ip_factor` multiplier applies only to the IP rules. *(coordinator's decision)*
- Cleanup (`app/cleanup.py`): deletes demo users older than a day (cascading orders, cards, sessions). It runs at
  API start (on Render Free, after every sleep) **and** before creating a demo account (deleting only demo older than a day,
  cheap), so the database does not grow even if the server does not sleep. *(coordinator's decision)*
- Sign-in screen: a "Try demo" button (secondary, under the main form; the mockup is by design-agent, both themes, approved by the owner).
  Press → `POST /api/auth/demo` → `/home`. On `429`, the error text goes in the existing place.

### Wake-up screen

- Vercel waits for an external server's response for up to 120 s, and Render holds the request while the service wakes up (~1 min), so on a
  cold start the request usually does not fail but hangs for a long time. The shared layer `src/api/http.ts`: if a request hangs longer than ~3 s,
  the app shows "Waking up the server…" (full screen over the current screen; mockup by design-agent, both themes) until
  it completes. Requests are **not** aborted and not retried on a timer (a repeated "Try demo" would create an extra account).
  Retry is only for `GET` on `502`/`503`/`504`, up to ~90 s in total. *(coordinator's decision during review)*

### Deployment

- Render: a service from `backend/Dockerfile`, auto-deploy from `main`. The start command on production: `alembic upgrade head && uvicorn
  ... --no-proxy-headers` (via a variable/script; the local compose does not change). Julia's seed on production is **not** run
  (`DEMO_PASSWORD` is not set), only stores and promos (separate the catalog seed from Julia's seed).
- Vercel: a project from the repository, auto-deploy from `main`; variables: `API_URL`, `PROXY_SECRET`, `NEXT_PUBLIC_MAPBOX_TOKEN`.
- Render variables: `DATABASE_URL` is the direct Neon address (not the pooler: transaction mode breaks asyncpg's prepared
  statements), scheme `postgresql+asyncpg://`, `ssl=require`, without `channel_binding`; `PROXY_SECRET`;
  `APP_URL`/`ALLOWED_ORIGINS` = `https://<project>.vercel.app`; `SESSION_COOKIE_SECURE=true`; `RESEND_API_KEY`, `MAIL_FROM`.
  The port comes from Render's `$PORT`.
- **E-mail on production is the Resend HTTP API.** Render Free blocks outgoing SMTP (ports 25/465/587). `app/mail.py`: if
  `RESEND_API_KEY` is set, sending goes through `https://api.resend.com/emails` with the standard `urllib` (no new packages), otherwise SMTP as
  now (locally Mailpit, e2e do not change). Logs are as now: only the recipient's domain. *(coordinator's decision)*
- **Vercel preview deployments are disabled** (only `main` is built): a preview has its own address, so the Origin check would reject sign-in, and
  with shared variables previews would go to the production API and production database. *(coordinator's decision)*
- The Vercel cache for external rewrites follows the response's `Cache-Control`: `no-store` on all API responses is mandatory (already there, the test
  must not be removed).
- The document `docs/deploy.md`: step by step for the owner: create accounts (Neon, Render, Vercel), where to get and where to enter
  each variable (without values), how to generate `PROXY_SECRET` (`openssl rand -hex 32`), restrict the Mapbox token by
  the site's URL in the Mapbox dashboard, how to roll back a deployment.
- HSTS: `*.vercel.app` is already in browsers' preload list; keep our `max-age=63072000; includeSubDomains` header, do not add `preload`
  (the domain is not ours).
- Remove support for the old `?token=` link in `/restore/new` (from handover M3).

### Check on production (coordinator, after deployment)

A checklist in `docs/deploy.md`, results in handover M3b:
- HTTPS and a redirect from http; page headers (CSP with nonce, HSTS, nosniff, Referrer-Policy, Permissions-Policy) and API
  (`no-store`, `nosniff`).
- Session cookie: `Secure`, `HttpOnly`, `SameSite=Lax`.
- A direct request to the Render address without the secret → 403; with a forged `X-Client-IP` via the site, the IP is not spoofed.
- The sign-in IP limit triggers on the 6th wrong attempt from one IP and does not affect another IP (a second device/network).
- "Try demo" in both themes: orders, tracking with the Mapbox map, profile, notifications; console without CSP violations.
- The first visit after sleep: the wake-up screen, then the app.
- Password reset for the owner's real account: the Resend e-mail arrives, the `#token=` link works.

## Tasks (a guide for the plan)

1. 🔒 Proxy with secret and IP: `src/proxy.ts` for `/api/*`, secret check and `client_ip` in the API (IPv6 by `/64`),
   `/api/health`, tests.
2. 🔒 "Try demo": a shared demo-data filler, `POST /api/auth/demo`, `is_demo`, a limit, cleanup of demo accounts,
   separation of the catalog seed and Julia's seed.
3. Mockups (design-agent): the "Try demo" button and the "Waking up the server…" screen, both themes, for the owner's approval.
4. Frontend: the "Try demo" button, the wake-up screen with request retry, e2e.
5. Deployment readiness: the start command on production (`$PORT`, migrations), e-mail via the Resend HTTP API, `docs/deploy.md`,
   remove `?token=`.
6. 🔒 Deployment and production check: the owner creates accounts and secrets per `docs/deploy.md`, the coordinator checks the checklist;
   handover M3b, threat model (new mitigations and risks), README (link to the demo).

## Left to the implementer's decision

- Exact names of headers/functions, the structure of the demo-data filler.
- How Next gets the IP on Vercel (per the documentation), details of request retry and timeouts.
- The format of `docs/deploy.md`; how to extract the production API start command (a script or a Render variable).
