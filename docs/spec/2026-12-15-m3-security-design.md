# M3 "Security": attempt limits, headers and CSP, boundaries, threat model

Status: approved by the owner 2026-12-15.

## Why

Per the roadmap, security is thought through as a whole **before** money (M4, Stripe) and the AI agent (M5–M6). After M2 and M2b, sign-in,
sessions and password reset are already real, but:

- password guessing is not limited at all, neither at sign-in nor in the profile (`PATCH /api/me` with `currentPassword`);
- there are almost no security headers (only `Referrer-Policy` on `/restore/new`), and no CSP;
- there is no request body size limit;
- the reset token sits in `?token=` and ends up in the Next and hosting request logs;
- there is no document showing what is protected, from whom and how.

For the portfolio this is the "security and limitations" section that an employer will see in the repository and on the live site.

Owner's decision: M3 is built and verified locally, and **right after it comes a separate small milestone "Deployment"** (Vercel +
free hosting for FastAPI and PostgreSQL), where what is visible only on HTTPS (HSTS, Secure cookie, IP via proxy, CSP with a
real map) is verified on a live address. So everything that depends on the proxy and HTTPS is made configurable in M3.

## Goals

1. Password and token guessing runs into limits: a `429` response with a clear text and `Retry-After`.
2. Every page is served with a strict CSP (scripts only with a one-time nonce) and a set of headers; the app,
   including the Mapbox map, works without CSP violations.
3. The API rejects bodies that are too large and state-changing requests from a foreign `Origin`; API responses are not cached.
4. The reset token does not reach the server in the address: the link is `/restore/new#token=…`.
5. Old sessions, reset links and attempt records are cleaned up.
6. There is a threat model (`docs/security/threat-model.md`) and a "Security" section in the README; dependencies and git
   history are checked for secrets.

## Non-goals

- Deployment, HTTPS, proxy and domain setup: the next milestone "Deployment".
- CAPTCHA, two-factor authentication, e-mail confirmation at registration.
- WAF, network-level DDoS protection: that is the hosting's concern.
- Protection from prompt injection and agent tool restrictions: M5–M6 (in the threat model, as a future surface).
- Updating dependencies without the owner's consent (an audit yes, updates only on their "yes").

## Anti-goals (failure, even if it "works")

- A limit reveals whether an e-mail is registered (different responses or timing for a known and an unknown address).
- Limits break normal operation: e2e, the Julia demo sign-in, sign-in after a correct password.
- A CSP with `'unsafe-inline'` or `'unsafe-eval'` for scripts in the production build.
- The `X-Forwarded-For` header is trusted from anyone, and then the IP limit is bypassed with one line.
- The attempts table holds plain IP addresses or e-mails.

## Constraints

- No new packages (neither Python nor npm), no new services (Redis, etc.).
- Next 16: request interception is `src/proxy.ts` (formerly middleware).
- Error texts are in English, in the existing places for errors; there are no new screens.
- Tasks with limits, Origin and the reset token are 🔒 (Opus).
- Checks are local (`pytest`, `lint`, `build`, `test:e2e`); we do not use GitHub Actions.

## Approaches (the owner's choice is "a" everywhere)

**Where to store attempt counters.**
(a) ✅ PostgreSQL, an attempts table, like the reset e-mail limit in M2b: survives a restart, shared across several instances,
no new packages. (b) Process memory (slowapi): resets on restart, each instance has its own, a new package.
(c) Redis: an extra service for this load.

**CSP.**
(a) ✅ A strict CSP with a nonce on every request, in `src/proxy.ts`; pages are rendered dynamically (unnoticeable for the app behind sign-in).
(b) A static CSP with `'unsafe-inline'`: it barely protects against an injected script.

**Reset token in the link.**
(a) ✅ In the fragment: `/restore/new#token=…`: the browser does not send the fragment to the server, so the token is neither in the Next/hosting logs
nor in the Referer. (b) Keep `?token=` and clean the logs: we have no control over hosting logs.

## How it works

### Attempt limits (backend)

- Table `attempts`: `id`, `kind` (string: `login`, `current_password`, `register`, `reset_request`, `reset_confirm`),
  `key_hash` (sha256 of the key: IP and e-mail are not stored in plain text), `created_at`; index `(kind, key_hash, created_at)`.
- Module `app/limits.py`: check the limit (before heavy work, before Argon2) and record the attempt. Exceeding →
  `429 {"message": "Too many attempts. Try again in N minutes.", "field": null}` and a `Retry-After` header (seconds).
- Limits (the window is sliding):

| What | Key | Counted | Limit |
|---|---|---|---|
| Sign-in | e-mail + IP | failed | 5 per 15 min |
| Sign-in | IP | failed | 30 per 15 min |
| Sign-in | e-mail | failed | 30 per hour |
| Current password in `PATCH /api/me` | user | failed | 5 per 15 min |
| Registration | IP | all | 10 per hour |
| Reset request | IP | all | 10 per hour (in addition to the e-mail limit from M2b) |
| Reset confirmation | IP | failed | 20 per 15 min |

- Sign-in: at the limit the `429` response is the same for a known and an unknown e-mail, and the password is not checked. A successful sign-in
  does not zero the failed attempts (the window just expires): simpler, and it does not let one "reset" the counter by signing in to one's own account.
- `/password-reset` still always answers `202`: its IP limit triggers silently in the background (the e-mail is not sent).
- **Client IP.** Next (the `/api/*` rewrite) does not append its own address to `X-Forwarded-For` but forwards the header sent by the browser
  as is; uvicorn by default (`proxy_headers` + `FORWARDED_ALLOW_IPS=127.0.0.1`) replaces `request.client.host`
  with this header if the request came from localhost. So in M3: in **all** API launches (compose, Playwright, README)
  uvicorn's proxy-headers are turned off (`--no-proxy-headers`), the client IP is the connection address, and `X-Forwarded-For` is not read
  at all. Locally all browsers behind Next share one IP (IP limits are shared), which is acceptable for development. How to get the real
  IP behind the hosting proxy (a trusted header and a check that the request came from the proxy) is decided by the "Deployment" milestone; in the code
  there is one function `client_ip(request)` that it will replace. *(coordinator's decision during spec review)*
- **Parallel requests do not bypass the limit.** The check and the recording of the attempt run in one transaction under a
  `pg_advisory_xact_lock` on the key; a failed attempt is recorded **before** the password check and deleted on success.
  Test: a batch of simultaneous wrong sign-ins → exactly 5 reach the password check, the rest get `429`.
  *(coordinator's decision)*
- **Tests must not run into limits.** A setting `rate_limit_ip_factor: float = 1` multiplies the IP limits;
  Playwright gives the API a large multiplier (all e2e run from one IP), and the per-account limits stay at their real values.

### API boundaries

- A request body larger than **16 KB** → `413 {"message": "Request is too large", "field": null}`, both by `Content-Length` and with
  streaming without it.
- A state-changing request (`POST/PATCH/PUT/DELETE`) with an `Origin` header that is not in `allowed_origins` (by default the origin
  from `app_url`; the setting is a comma-separated list, to open dev from a phone by an address on the network) → `403 {"message": "Forbidden origin", "field": null}`. Without `Origin` (curl, pytest) it passes:
  browsers always send it, and CSRF is possible only from a browser.
- API responses: `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.

### Headers and CSP (frontend)

- `src/proxy.ts` creates a nonce on every page request and sets the CSP; Next itself adds the nonce to **its own** scripts.
  Our inline theme script (`themeInitScript` in `src/app/layout.tsx`) gets the nonce manually (via `headers()`).
- CSP (production): `default-src 'self'`; `script-src 'self' 'nonce-…' 'strict-dynamic'`; `style-src 'self' 'unsafe-inline'`
  (styles are an acceptable compromise: Mapbox and React set inline styles, while scripts remain strict); `img-src 'self' data: blob:`
  and Mapbox tiles; `font-src 'self'`; `connect-src 'self'` and `https://api.mapbox.com`, `https://events.mapbox.com`;
  `worker-src blob:`; `child-src blob:`; `frame-ancestors 'none'`; `base-uri 'none'`; `form-action 'self'`; `object-src 'none'`.
  In `next dev` what hot reload needs is additionally allowed (`'unsafe-eval'`, websocket), in dev only.
- Other page headers: `Strict-Transport-Security: max-age=63072000; includeSubDomains` (production),
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` (on `/restore/new`, `no-referrer`,
  as now), `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`.

### Reset token in the fragment

- E-mail: `{APP_URL}/restore/new#token=<token>`. `/restore/new` reads the token from `location.hash` and removes it immediately.
- Old e-mails with `?token=` (before this milestone) keep working: the page reads both `?token=` and `#token=` (the links live
  30 minutes, so `?token=` support can be removed in the next milestone).

### Cleanup

- `app.cleanup.run()`: deletes expired sessions, `password_resets` and `attempts` rows older than a day. It is called at API start;
  a schedule on the hosting is the "Deployment" milestone.

### Threat model and checks

- `docs/security/threat-model.md`: assets (accounts, sessions, card data, only brand/last4/exp/holder, orders and addresses,
  Resend and Mapbox keys), actors (anonymous, user, another user, hosting owner), entry points (pages,
  `/api/*`, e-mails), threats by STRIDE with mitigations and links to code/tests, residual risks (for example, locking out a victim's sign-in
  via the e-mail limit; guessing from many IPs), future surfaces (Stripe webhooks: M4, LLM and agent tools: M5–M6).
- Secrets: an inventory (where they are, who sees them, how to rotate), a one-time check of git history for leaked keys (by pattern search,
  without new tools), the result goes in the threat model.
- Dependencies: `npm audit` and `uvx pip-audit` (not added to the project), the result goes in the threat model; updates only with
  the owner's consent.
- README: a "Security" section: short, with a link to the threat model.

### Tests

- pytest: each limit (triggers at N+1, `Retry-After`, the window expires), an identical `429` for a known and an unknown
  e-mail, a forged `X-Forwarded-For` does not affect the limit, a race of parallel wrong sign-ins, 413 (with and without `Content-Length`), 403 for a foreign `Origin`, API headers, cleanup.
- Production CSP: the CSP builder function is checked by a unit test (`tests/unit`): in production `script-src` has no
  `'unsafe-inline'`/`'unsafe-eval'`, and has a nonce and `'strict-dynamic'`; QA additionally runs `next build && next start`
  on its own port and checks the headers and console. e2e run on `next dev` (dev CSP). *(coordinator's decision)*
- e2e: on all screens (both themes) there are no CSP violations in the console; page headers are in place; sign-in over the limit shows
  "Too many attempts…"; password reset via a link with `#token=`.
- The Mapbox map with a real token does not load in e2e (there is no token there); its operation under CSP is checked by the coordinator on
  the owner's dev server and then by the "Deployment" milestone.

## Tasks (a guide for the plan)

1. 🔒 Attempt limits: table, `app/limits.py`, sign-in/profile/registration/reset, `client_ip`, `--no-proxy-headers`, a multiplier for e2e.
2. 🔒 API boundaries: 413, Origin, API response headers.
3. 🔒 Reset token in the fragment (backend + `/restore/new` + e2e).
4. CSP with nonce and page headers (`src/proxy.ts`), e2e without CSP violations.
5. Cleanup of old records.
6. Threat model, secrets, dependency audit, README; handover M3.

## Left to the implementer's decision

- Exact function names and the structure of `app/limits.py`; how exactly to read the body for the 16 KB limit.
- Rounding of `N minutes` in the text (up, minimum 1).
- How to check CSP in e2e (the `console` / `securitypolicyviolation` event).
- The threat model format (a STRIDE table or a list); the main thing is that each mitigation links to code or a test.
