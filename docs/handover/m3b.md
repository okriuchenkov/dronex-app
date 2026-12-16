# Handover: milestone M3b (deployment)

State as of 2026-12-16: the milestone is closed. The site is https://dronex-app.vercel.app, the API is https://dronex-api-naxe.onrender.com
(it answers `403` when accessed directly); the production check passed (section 5). Spec:
[`docs/spec/2026-12-15-m3b-deploy-design.md`](../spec/2026-12-15-m3b-deploy-design.md), plan:
[`docs/plans/2026-12-15-m3b-deploy.md`](../plans/2026-12-15-m3b-deploy.md), deployment guide: [`docs/deploy.md`](../deploy.md),
threat model: [`docs/security/threat-model.md`](../security/threat-model.md), previous milestone: [`m3.md`](m3.md).

Why: a live demo by link for the portfolio. An employer opens the site and gets into the app with data in one click.
At the same time, real HTTPS lets us check what M3 could not check locally (`m3.md`, section 6): the client IP behind a proxy,
HSTS, the `Secure` cookie, CSP with the Mapbox map.

## 1. What was done (tasks #117–#122)

| Task | PR | Result |
|---|---|---|
| #117 M3b.1 🔒 | #125 | The `/api/*` proxy in `src/proxy.ts` with `X-Client-IP` and `X-Proxy-Secret`, secret check in `_Boundaries`, `client_ip` from `X-Client-IP` only with the right secret, IPv6 by `/64` (`ip_key`), `GET /api/health`; the rewrite was removed from `next.config.js` |
| #118 M3b.2 🔒 | #124 | `POST /api/auth/demo`: a demo account per visitor (`app/demo.py`, `User.is_demo`, migration `0004`), limits 5/h per IP and 300/day, cleanup of demos older than a day; the catalog seed is separated from the Julia seed (`seed --catalog`) |
| #119 M3b.3 | #123 | Mockups "Try demo" and "Waking up the server…", both themes: `docs/design/m3b-demo/` |
| #120 M3b.4 | #126, #128 | The "Try demo" button, the waking-up screen, a `GET` retry on 502/503/504 in `src/api/http.ts`; #128: stable focus return after the waking-up screen |
| #121 M3b.5 | #127 | `backend/start-prod.sh`, e-mail via the Resend HTTP API, `docs/deploy.md`, the `?token=` link is no longer accepted |
| #122 M3b.6 🔒 | #129, #130, #131 | #129: threat model, README, CLAUDE.md, this handover; #130: `envfile.env_path` in the Docker image; #131: `DATABASE_URL` and other settings do not get into the log on a parse error, production check results. Deployment by the owner, check by the coordinator (2026-12-16) |

Checks as reported by the PRs: #127: pytest 163, e2e 211; #126: pytest 150, e2e 215; #128: `waking.spec.ts` and
`demo.spec.ts` × 8 repeats, 96 passed; PR #131: pytest 167.

## 2. How it works

**Scheme.** Browser → Vercel (Next, `src/proxy.ts`) → Render (FastAPI in Docker, `backend/start-prod.sh`) → Neon (PostgreSQL).
The browser still goes only to its own `/api/*` address, the session cookie is `SameSite=Lax`, CORS is not needed.

**Proxy and secret.** `src/proxy.ts` for `/api` and `/api/*` (a separate matcher entry, without the prefetch exception) does a
`NextResponse.rewrite` to `API_URL` and replaces the request headers:
- `x-client-ip`: on Vercel (`process.env.VERCEL`) from `x-real-ip`, which Vercel sets itself; outside Vercel always `127.0.0.1`
  (a client could forge `x-real-ip`);
- `x-proxy-secret`: from `PROXY_SECRET`, and if it is not set, the browser's header is removed.

`API_URL` and `PROXY_SECRET` are server variables (not `NEXT_PUBLIC_*`), read at run time and not included in the build.

In the API (`backend/app/errors.py`, `_Boundaries`) the secret is checked first, with `hmac.compare_digest`. A wrong or missing
secret → `403 {"message": "Forbidden", "field": null}` with `no-store`/`nosniff`; only `GET /api/health` is let through
(`{"ok": true}`, no DB: the Render check). With the right secret `scope["state"]["via_proxy"]` is set, and `limits.client_ip`
takes the IP from `X-Client-IP`. If `PROXY_SECRET` is empty (locally, pytest), everything is as in M3: the connection address, and `X-Client-IP`
is not read. `X-Forwarded-For` is not read anywhere, and uvicorn is also started with `--no-proxy-headers` in production.

**IPv6 by `/64`.** `limits.ip_key` is called inside `client_ip`, so all keys with an IP get `/64`, including the e-mail+IP key of
sign-in. `::ffff:a.b.c.d` is treated as its own IPv4.

**"Try demo".** `POST /api/auth/demo` (`routers/auth.py::demo`):
1. `demo.catalog`: stores from the catalog seed; if there are none, `503 Demo is not available`, and the attempt is not spent;
2. `hit` on the `DEMO` rules (5/h per IP, `per_ip`) and `DEMO_ALL` (300/day per service) under an advisory lock;
3. `demo.purge_old`: deleting demos older than a day;
4. `demo.create`: the user `demo-<uuid>@demo.dronex.invalid`, the name Julia Mayer, a random password (only the hash), the data
   via `fill_demo` shared with the seed, with unique tracking numbers (on a collision up to 3 attempts in `begin_nested`);
5. a session, response `201 {email, name}`.

Demo users and their orders, cards and sessions are deleted by cascade: at API start (`cleanup.run`) and before each new demo.
In production Julia is not created: `start-prod.sh` runs only `python -m app.seed --catalog`.

**The waking-up screen.** `src/api/http.ts`: a request longer than 3 s shows "Waking up the server…" (`WakingUp` in
`src/app/layout.tsx`, the rest of the `body` content is `inert` meanwhile). After 90 s (`GIVE_UP`) the screen is hidden. A `GET`
is aborted and gives the screen error, a `POST` is neither aborted nor retried. On Sign In after 90 s a `LoadError`
with "Try again" is shown. Only `GET` is retried, on 502/503/504 (pauses from 0.5 to 5 s, up to 90 s in total).

**Production start.** `backend/start-prod.sh`: `alembic upgrade head`, `python -m app.seed --catalog`,
`uvicorn … --port "${PORT:-8000}" --no-proxy-headers`. This is the Docker Command in Render. `CMD` in the `Dockerfile` and compose did not change.

**E-mail.** `app/mail.py::send`: if `RESEND_API_KEY` is set, a POST to `https://api.resend.com/emails` via `urllib`
(10 s timeout, its own `User-Agent`), otherwise SMTP as before (Mailpit locally). Errors are not propagated, and only
the recipient domain and the error type go to the log.

**Reset link.** `/restore/new` reads only `#token=`; the old `?token=` form shows "invalid or expired".

## 3. Owner's decisions

- Free hosting with sleep: Render Free + Neon Free + Vercel, the domain `*.vercel.app`. The first visit after a pause takes up to a minute.
- Visitors sign in via "Try demo": each has their own account. A shared demo account with a password on the screen was rejected.
- Resend without its own domain: reset e-mails in production reach only the owner.
- The `docs/design/m3b-demo/` mockups were approved as is (2026-12-15): "Try demo" is a secondary button under "Next" with a hint,
  the waking-up screen has no seconds counter and no progress.
- A request longer than ~90 s: the waking-up screen is hidden and the existing `LoadError` with "Try again" is shown, there is no separate
  screen.

## 4. How to check locally

```bash
docker compose up -d db mail
cd backend && uv run pytest          # test_proxy_secret.py, test_demo.py, test_mail.py, test_cleanup.py
npm run lint && npm run build && npm run test:e2e   # api-boundaries, demo, waking, password-reset
```

e2e generates a random `PROXY_SECRET` per run, shared by the API and Next (`playwright.config.ts`). The measures and tests for
each threat are in the [threat model](../security/threat-model.md).

## 5. Production check

The checklist is [`docs/deploy.md`](../deploy.md), section 8. Checked by the coordinator on 2026-12-16 (`curl` and a browser), password reset by
the owner. The `X-Proxy-Secret` from `src/proxy.ts` reaches the API (via the site it is `401`, not `403`), and forged IP headers have no effect.
`X-Client-IP` also reaches it: the API tells visitors apart by IP (a check from a second IP, see the sign-in limit row below).
The fallback path from the spec was not needed.

Site address: https://dronex-app.vercel.app. API address: https://dronex-api-naxe.onrender.com.

| Item | Result |
|---|---|
| Health Check in Render is green | ✅ `GET /api/health` → `200 {"ok":true}`; `HEAD` → `403` (expected, section 7 of the threat model) |
| HTTPS, redirect from http; page and API headers | ✅ `http://` → `308` to `https://`. Pages: CSP with a nonce and `strict-dynamic`, `Strict-Transport-Security: max-age=63072000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`. API via the site: `Cache-Control: no-store`, `nosniff`, `x-vercel-cache: MISS` |
| Session cookie: `Secure`, `HttpOnly`, `SameSite=Lax` | ✅ `dronex_session`: `HttpOnly; Secure; SameSite=lax; Path=/; Max-Age=2592000` |
| Render without the secret → `403`; forged headers via the site do not help | ✅ Render directly without the secret and with a forged `X-Proxy-Secret` → `403` (`/api/shops`). Via the site a forged `X-Proxy-Secret` is overwritten (the response is `401`, a session is needed, not `403`). A foreign `Origin` on `POST /api/auth/demo` → `403` |
| Sign-in limit per IP: the 6th wrong attempt from one IP, another IP is not affected | ✅ 6 wrong attempts via the site, each with different forged `X-Client-IP`/`X-Forwarded-For`/`X-Real-IP` → `401×5, 429`: forging the IP does not help. Another IP is not affected, checked from a second IP (2026-12-16): after the coordinator's 6 wrong sign-ins for one e-mail (`401×5, 429`), the owner on a phone over a mobile network entered the same e-mail with a wrong password → `401`, not `429`. So `X-Client-IP` reaches the API and the `login_email_ip` key tells visitors apart |
| The secret and the API address are not in the client | ✅ The client JS of the `/sign` page has neither the Render address nor `x-proxy-secret` |
| "Try demo" in both themes; console without CSP violations | ✅ "Try demo" → `201`, `/home`; tracking with the Mapbox map (production token with URL restriction) in dark and light themes, profile, notifications. Console without CSP violations; the only `401` is the session check before sign-in. The light tiles took a few seconds to load in the coordinator's browser pane |
| First visit after sleep: the waking-up screen, then the app | ✅ After ~18 min of idle: "Waking up the server…", less than 50 s later the home screen with orders |
| Password reset for the owner's account | ✅ The Resend e-mail arrived, the `#token=` link worked (checked by the owner) |

## 6. Lessons of the milestone

- **`ip_key` in one place.** In the first version of #125 `/64` was applied in `hit` only to the `per_ip` rules, and the e-mail+IP key of
  sign-in stayed without `/64` (review). Moved to `client_ip`, test `test_ipv6_email_ip_key_grouped_by_64`.
- **Resend and `User-Agent`.** Cloudflare in front of Resend blocks `Python-urllib`, so the request has its own `User-Agent`
  (`test_resend_http_request`).
- **Neon: a direct connection.** The pooler's transaction mode (`-pooler`) breaks asyncpg prepared statements;
  `DATABASE_URL` has the scheme `postgresql+asyncpg://` and `?ssl=require` without `channel_binding` (`docs/deploy.md`, section 2).
- **503 in tests.** With the `GET` retry on 503, old tests that simulated a failure with status 503 were switched to 500 (#126).
- **Unstable focus return** (#128): the focus returned after one frame, while "Try demo" was sometimes still `disabled`.
  Now there are attempts for up to ~0.5 s, and the focus is not grabbed if it was already placed on another element.
- **The image was not run before production** (#130): `envfile.env_path` crashed in Docker on the path `/app` (it has a single parent), while the tests
  ran from the working copy and did not build the image. Lesson: the deployment QA builds and starts the image itself: `docker build` and
  `./start-prod.sh` on a clean database.
- **The database password in the log.** A `DATABASE_URL` with `%40` instead of `@` before the host crashed startup, and the SQLAlchemy `ValueError` quoted
  the string, password included, into the Render log. Now `app/db.py::parse_db_url` answers `DATABASE_URL is not a valid database URL`
  without the original error (`test_db_url.py::test_bad_url_error_hides_password`), and `docs/deploy.md` (step 2) explains where
  `%40` is needed. After the incident the password should be changed (`docs/deploy.md`, "Rollback").

## 7. Handed over / Deferred

Review nits not fixed in M3b:
- `prefers-reduced-motion` only slows down the waking-up screen spinner rather than stopping it.
- Portals opened during the waking-up screen do not get `inert`: `inert` is set only on the `body` content.
- `tsc` complains about `public/logo.png`.
- There is no unit test for the `GET` retry in `src/api/http.ts` (the behavior is covered by e2e `waking.spec.ts`).
- `password-reset.spec.ts` is unstable under load: the field is filled before hydration.

The rest:
- Cleanup schedule: Render Free has no cron. Cleanup runs at API start (after every sleep) and before a new demo (M7).
- Residual risks of M3b (a shared `PROXY_SECRET` in two dashboards, trust in `x-real-ip`, the demo ceiling, a second demo account
  after "Try again", `HEAD /api/health` → 403): the [threat model](../security/threat-model.md), section 7.
- Deferred from M3: [`m3.md`](m3.md), section 7.
