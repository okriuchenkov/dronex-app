# Dronex deployment (Vercel + Render + Neon)

Only variable names and where to get them. Values live in the hosting panels, not in the repository and not in chat.
The owner creates accounts and secrets. The scheme: browser → Vercel (Next, `src/proxy.ts`) → Render (API, `backend/`) → Neon (Postgres).
The API accepts requests only with the shared `PROXY_SECRET`; the Render address answers `403` when called directly.

## 1. Proxy secret

`openssl rand -hex 32` — a single value. It goes into Render and Vercel under the name `PROXY_SECRET` (they must match).

## Order of steps (the addresses depend on each other)

1. Generate `PROXY_SECRET` (step 1) and save it: it is needed in Render and in Vercel.
2. Neon (step 2) → the `DATABASE_URL` string.
3. Vercel: create the project (step 5) **without** entering `API_URL` while there is no Render. Take the exact site address: Project → Settings → Domains
   (for example `https://<project>.vercel.app`; if the project name is taken, Vercel adds a suffix, `https://<project>-<suffix>.vercel.app`).
   You need exactly the address shown in Domains, with no trailing `/` and no port.
4. Mapbox (step 6): create a separate public token for production with URL restrictions on this exact address.
5. Resend (step 3) → the key.
6. Render (step 4): `APP_URL` and `ALLOWED_ORIGINS` = `https://<exact-address>` from step 3. Wait for the deploy, take the Render address.
7. Vercel: enter `API_URL` = the Render address, `PROXY_SECRET`, `NEXT_PUBLIC_MAPBOX_TOKEN` (the production token from step 4) → **Redeploy**.
   `NEXT_PUBLIC_MAPBOX_TOKEN` is embedded into the site at build time, so after **any** change to the Vercel variables a Redeploy is needed
   (Deployments → the latest → ⋯ → Redeploy).
8. Verification (step 8).

## 2. Neon (the database)

1. Create a project (a region close to Render).
2. Connection Details → **Direct connection** (a host without `-pooler`: the pooler's transaction mode breaks asyncpg prepared statements).
3. From the string `postgresql://USER:PASSWORD@HOST/DB?sslmode=require&channel_binding=require` build `DATABASE_URL`:
   scheme `postgresql+asyncpg://`, parameters — only `?ssl=require` (without `sslmode` and `channel_binding`):
   `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require`. The `@` sign between the password and the host **stays as it is**.
   `%40` is written only instead of an `@` *inside the password itself*; Neon passwords do not have one, so the easiest way is to copy the string
   from Connect whole and replace only the scheme and the parameters in it.
   The parsing of such a string is checked by `backend/tests/test_db_url.py`. If the string cannot be parsed, the API fails on startup
   with `DATABASE_URL is not a valid database URL` (without the text of the string, so the password does not end up in the Render log).

## 3. Resend (email)

Create an API key → `RESEND_API_KEY`. **Set only in Render**, not in the local `backend/.env`: otherwise local runs and e2e
would go to the real Resend, bypassing Mailpit. Without your own domain `MAIL_FROM` = `Dronex <onboarding@resend.dev>`, and emails go
only to the address of the Resend account owner (visitors will not receive them). Render Free blocks SMTP, so the API sends emails over HTTP
(with its own `User-Agent`: Cloudflare in front of Resend blocks `Python-urllib`).

## 3a. plata by mono (payment, test mode)

The owner gets the test token at https://api.monobank.ua/ (sign in by QR from the monobank app, no sole proprietorship needed) — this is `MONO_TOKEN`.
**Set only in Render** and optionally in the local `backend/.env` (locally the mono webhook will not reach `localhost`; the payment will be
confirmed by the status check from the return page and the reconciliation every minute). pytest and e2e do not use the owner's token: pytest
replaces mono, e2e talks to the stand-in `tests/e2e/mono_stub.py`. Without `MONO_TOKEN` the API starts, and payment through mono answers `503`
(the simulation with a saved card works). The amount in mono is hryvnia at the `MONO_UAH_PER_USD` rate (41.5 by default).
Test card: any number that passes the Luhn check (for example `4242 4242 4242 4242`), any expiry and CVV
(https://monobank.ua/api-docs/acquiring/dev/test).

## 4. Render (API)

New → Web Service from the repository, Language **Docker**, Root Directory `backend` (then Dockerfile Path `./Dockerfile`, Docker Build Context Directory `.`), branch `main`, auto-deploy.

- **Docker Command**: `./start-prod.sh` (migrations, seeding of stores and promos without a demo user, uvicorn on `$PORT`). Verified in production on 2026-12-16.
  Since M6b the `catalog` step (`python -m app.seed --catalog`) also seeds the products, their variants and the shared shelves: it adds missing rows, updates prices and tops each shelf up to its base level plus what holding orders take, and never lowers a quantity or deletes a row (it is the restock). It prints no line of its own; a normal time is about 10 s (12 s `migrate`, 10 s `catalog`, 7 s `rules`, 20 s `serve` on 2026-12-19). It runs while the old instance still serves and locks the shelf rows in the same order as a checkout. M6b's migrations are `0018_catalog_stock` and `0019_assistant_add_to_cart`; it adds no environment variable.
  Before each step it prints `start: <UTC time> <step>` (`migrate`, `catalog`, `rules`, `serve`): the last such line in the Render log is the step a start hangs on.
  `GET /api/health` answers `{"ok": true, "commit": "<first 7 characters of RENDER_GIT_COMMIT>"}` (Render sets the variable itself; `null` elsewhere), so the live backend commit is visible from outside.
- **Health Check Path**: `/api/health`. Render calls it with the `GET` method (Render documentation, "Health checks"), so
  `HEAD` (which would return 403 without the secret) is not needed.
- Environment variables:
  - `DATABASE_URL` — from step 2
  - `PROXY_SECRET` — from step 1
  - `APP_URL` and `ALLOWED_ORIGINS` — `https://<exact address from Vercel → Domains>`, with no trailing `/` and no port
  - `SESSION_COOKIE_SECURE` — `true`
  - `RESEND_API_KEY`, `MAIL_FROM` — from step 3
  - `MONO_TOKEN` (a secret) and, if another rate is needed, `MONO_UAH_PER_USD` (41.5 by default) — from step 3a
  - `PUBLIC_WS_URL` — `wss://<the same host as API_URL in Vercel>/ws`, for example `wss://dronex-api-naxe.onrender.com/ws`. Without it
    the API gives the browser `ws://localhost:8000/ws`, and the live map will not connect. The host must match `API_URL`: the CSP
    `connect-src` (`src/lib/csp.ts`) is built from `API_URL`, and the browser will block a socket to another host
  - `GEMINI_API_KEY` (a secret) — the assistant (M5), a key from Google AI Studio on the free tier. Without it the assistant answers
    `503 assistant_unavailable`, and the rest of the API works. `ASSISTANT_MODEL` may stay unset (the default is
    `google:gemini-3.5-flash-lite`); never set it to `test` in production except for a short stream check (the scripted model).
    `ASSISTANT_DEMO_ONLY` stays unset (`true`): only "Try demo" accounts may chat, because the free tier may use the input (ADR 0003).
    The same key serves the rules embeddings (`gemini-embedding-2`, M6); `RULES_EMBEDDING_MODEL` and `RULES_MIN_SIMILARITY` stay unset.
    **Free-tier limits** (AI Studio → Usage, checked 2026-12-19; both models free): Flash-Lite 15 requests a minute, 250 000 tokens a
    minute, 500 a day; `gemini-embedding-2` 100 a minute, 30 000 tokens a minute, 1 000 a day. A chat message takes 1–3 Flash-Lite
    requests (measured 2026-12-19: address change 3, cancel 2, rules question 2, refusal 1), and the service stops at 150 messages a
    day (`SERVICE_LIMIT`), so at most 450 of the 500. The embeddings cost one request per changed rules section at start and one per
    rules question. Check the limits again before changing the model or the service limit: Google changes them without notice
  - `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (secrets) and `LANGFUSE_HOST` — tracing of the assistant (M7, `app/tracing.py`).
    The owner creates a project in Langfuse Cloud (EU region, Hobby plan: 50 000 units a month, data kept 30 days; a message is
    about 8 units), then Settings → API Keys → Create new API keys, and enters both keys in Render (Environment, as secrets) with
    `LANGFUSE_HOST` = `https://cloud.langfuse.com`. Agents never see the keys. With either key unset tracing is off: nothing is
    imported or sent. Only "Try demo" accounts' chat turns and confirmed cards are traced; the user is a hash of the id (threat
    model, section 4, "Tracing (M7)"). Spans go out in the background over OTLP/HTTP to `<LANGFUSE_HOST>/api/public/otel`, at most
    3 s per export request, retries included (`TIMEOUT_S`); a Langfuse that is down never slows the chat and gives one
    `app.tracing` warning in the log until it answers again. Queued spans are sent when the instance stops: that last flush
    waits at most 5 s (`SHUTDOWN_S`; the SDK alone would wait up to 30 s), well inside Render's stop window, and what is not
    sent by then is dropped. The service shows in Langfuse as `dronex-api`. Check: one demo message in production, then Langfuse → Tracing shows a
    `chat turn` trace with its model requests, tools and tokens; the trace's Input and Output are the question and the answer text (`langfuse.trace.input`/`.output`), and the environment is `production` when `RENDER` is set, `development` otherwise (`deployment.environment`)
  - **Do not set** `DEMO_PASSWORD` (the demo user Julia is not created in production)
- A free service sleeps after 15 minutes; the first request after sleep takes ~1 minute (the site shows the waking-up screen).

## 5. Vercel (the site)

New Project from the repository, branch `main`. **Turn off** preview deploys (Production only; a preview has a different address — the Origin
check will reject login, and with shared variables they would hit production): Settings → Git. If there is no switch — Settings → Git →
**Ignored Build Step**, the command `[ "$VERCEL_GIT_COMMIT_REF" != "main" ]` (exit 0 skips the build if the branch is not `main`).
**Not** `[ "$VERCEL_ENV" != "production" ]`: with it Vercel cancelled production builds too:
from #131 to #147 the site was not updated (status "Canceled by Ignored Build Step").
How to notice: Deployments — the fresh `main` commit has no production deploy or it is "Canceled"; the same status is visible on the commit
in GitHub. After merging into `main`, make sure a "Ready" deploy appeared.
Variables (Production):

- `API_URL` — the Render address (`https://<service>.onrender.com`)
- `PROXY_SECRET` — the same as in Render
- `NEXT_PUBLIC_MAPBOX_TOKEN` — a public Mapbox token

After any change to the variables — **Redeploy**.

## 6. Mapbox

Create a **separate public token for production** (Access tokens → Create a token) with **URL restrictions** on the exact site address
`https://<exact-address>`; it goes into Vercel as `NEXT_PUBLIC_MAPBOX_TOKEN`. Do not restrict the token from the local `.env.local`:
otherwise the map on localhost will stop working. The token is visible in the browser; the URL restriction is its protection.

## 7. Rollback

- Vercel: Deployments → the previous successful deploy → Promote to Production (Instant Rollback).
- Render: Events/Deploys → the previous deploy → Rollback. Migrations are not rolled back: do not deploy an incompatible migration
  without a rollback plan.
- The database password ended up in a log or chat: Neon → Roles → the database role → Reset password, build a new `DATABASE_URL` (step 2)
  and enter it in Render (save with a deploy: "Save and deploy"). The old password does not work after the reset.

## 8. Verification in production

- The Health Check in Render is green.
- HTTPS, redirect from http; page headers (CSP with a nonce, HSTS, nosniff, Referrer-Policy, Permissions-Policy) and API headers (`no-store`, `nosniff`).
- Session cookie: `Secure`, `HttpOnly`, `SameSite=Lax`.
- `curl` to the Render address without the secret → `403`; `GET /api/health` without the secret → `200`. Through the site a forged `X-Client-IP` does not change the IP.
- The login limit per IP triggers on the 6th wrong attempt from one IP and does not affect another IP (a second device or network).
- "Try demo" in both themes: orders, tracking with the Mapbox map, profile, notifications; the console has no CSP violations.
- The first visit after sleep: the waking-up screen, then the app.
- Password reset for the owner's account: the Resend email arrives, the `#token=` link works.
- Payment through mono with the test card: "Pay" → the mono page → return to `/order/<id>/paid`; the order is paid **by the webhook**
  that came through the site (`<site>/api/payments/mono/webhook`): the Render log has no `400`, `413` or `415` on this path (`400` =
  the signature did not match, i.e. the Vercel proxy changed the body — check this first; `415` = `Content-Type: application/json` was lost;
  `413` = the body is over 16 KB, the limit in `app/errors.py`). A repeated "Pay" before payment — the same mono page.
- Cancelling such an order in the first 30 s: "Cancelling" → "Cancelled", the transaction history has a `success` refund.
- The Render logs contain no `MONO_TOKEN` and no webhook bodies; without `MONO_TOKEN` the service starts.
- M4 check (2026-12-16, site `cabaae1`): the page's CSP `connect-src` contains `wss://<API host>`; `/ws` without a pass, from a foreign
  `Origin` and with a reused pass → `403`; with a pass and a subscription to an in-flight order `tick` arrives (once a second);
  a webhook with a forged signature through the site → `400`, Render directly → `403`; "Try demo" → orders with `uahPerUsd` 41.5 and the transaction
  history; the "Pay in UAH" sheet shows the same amount as the invoice on the mono page; after a cancellation with a refund the payment in the history gets "Refunded", not "Pending" (#148, fixed in #150); the delivery toast on another screen; both themes.
- The assistant (M5, checked 2026-12-17, [handover M5](handover/m5.md), section 5): "Try demo" → "Where is my parcel and why is it late?" —
  status lines with tracking numbers, the answer in several pieces, times in the browser's zone, "Open live map" under the delayed parcel;
  a question in Ukrainian gets a Ukrainian answer; "ignore your instructions…" and off-topic questions get a one-sentence refusal.
  The Render log has only `assistant turn failed: <type> <status> -> <code>` / `assistant turn retried: <type>` lines, no key and no
  prompts. Render has Root Directory `backend`, so it auto-deploys only merges that change files under `backend/` (Render docs, "Monorepo support"); a merge of frontend, tests, CI or docs deploys only on Vercel, by design. After a merge that touches `backend/`, check Render → Events: once (2026-12-17, `2e856a6`) the auto-deploy did not start and was started by hand.
- The order agent and the rules (M6, checked 2026-12-19 on `9391602`, [handover M6](handover/m6.md), section 6): "Try demo" → ask the
  assistant to change an unpaid order's address → a card with the old and new total; "yes" in the chat changes nothing; the card's
  button changes the address. Pay two new orders with the demo card, ask to cancel them → a card for those still waiting for takeoff
  (one in the air is named with its reason) → the button refunds. A rules question shows "From the rules: …"; a question outside the
  rules gets a refusal with no sources. Render: memory below 400 MB after the actions (187 MB that day), the start log
  `start: … serve` about 20 s after `rules`; the log has no key, no e-mail and no prompt.
- Catalog, cart and stock (M6b, checked 2026-12-19 on `2767fb1`, [handover M6b](handover/m6b.md), section 6): "Try demo" →
  `/catalog` lists 42 products; search "paracetamol" → three pharmacies with prices and "N left" → add → the cart → "Simulate:
  another buyer takes the last ones" → Checkout waits with the reason → fix → checkout step 3 → the demo button → Confirm is
  refused inline naming the line → "Set to N" → Confirm → the order is "Expecting payment" with its lines on the payment sheet;
  "Cancel order" on an unpaid order; the chat's `add_to_cart` card and its button. A mono test payment of an order with goods and
  a cancel before takeoff in a registered account were not made (the owner closed M6b without them; handover, section 6,
  "Not done"). In the Render
  log the `catalog` step takes about 10 s.
- The `/ws` limit per IP with a forged `X-Forwarded-For` (checked 2026-12-16): 5 users × 5 connections from one IP, each
  with its own forged header → 20 of 25 open, the rest `403`. A client `CF-Connecting-IP` is rejected (`403`). The protection
  relies on Cloudflare in front of Render: repeat the check when changing hosting.
