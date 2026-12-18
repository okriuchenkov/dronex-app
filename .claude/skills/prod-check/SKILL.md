---
name: prod-check
description: Runs read-only smoke checks of the Dronex production (Vercel site + Render API). Use when asked to check prod status ("is prod up?" or similar question), after a deploy or merge to main, after changing Render/Vercel variables or hosting, or as the first check when a production problem is reported. Does not make payments or call the Monobank API.
---

# Production check

SITE: https://dronex-app.vercel.app
API: https://dronex-api-naxe.onrender.com

## Checks

Run every check, even if an earlier one fails. Only if the API does not answer in step 1, skip steps 4–7.

1. **Site and API are up.** `GET <SITE>/` → `200`; `GET <API>/api/health` → `200`.
   The first request after Render's sleep can take up to a minute: wait, do not report it as down.
2. **Production runs the latest main.** The newest `Production` entry of
   `gh api repos/okriuchenkov/dronex-app/deployments` has the same SHA as `git rev-parse origin/main`
   (run `git fetch` first). A mismatch means Vercel skipped the build. If main changed in the last few minutes, wait 2 minutes and check again before reporting a mismatch
   **API runs the latest backend commit.** With `<commit>` from the answer of `GET <API>/api/health`,
   `git diff --quiet <commit> origin/main -- backend` exits `0`: no change to `backend/` on main is missing from the deployed
   commit (a docs-only head of main, or a redeploy of an older commit with the same `backend/`, is not a mismatch).
   A mismatch within a few minutes of a merge means the Render deploy is still running: wait and check again.
   If it stays, look in the Render log for the last `start: <time> <step>` line: that step is where the start hangs.
3. **CSP allows the WebSocket.** The `content-security-policy` header of `<SITE>` has
   `wss://dronex-api-naxe.onrender.com` in `connect-src`.
4. **API is not open directly.** `GET <API>/api/orders` (straight to Render, without the site) → `403`.
5. **Forged webhook is refused.** `POST <SITE>/api/payments/mono/webhook` with header `X-Sign: AAAA`
   and a JSON body → `400`.
6. **"Try demo" works.** `curl -c <cookie file> -X POST <SITE>/api/auth/demo -H "Origin: <SITE>"` → `201`.
   Put the cookie file in the session scratchpad, never in the repository.
   With that cookie (`-b <cookie file>`) `GET <SITE>/api/orders` returns orders, each with `uahPerUsd`.
7. **WebSocket.** Run from the repository root:
   `cd backend && ~/.local/bin/uv run python ../.claude/skills/prod-check/scripts/ws_check.py <cookie file>`
   The script gets tickets with the demo cookie and checks:
   - connect without a ticket → `403`;
   - connect with a ticket and a foreign `Origin` → `403`;
   - connect with a fresh ticket and `Origin: <SITE>`, subscribed to an order in flight → `tick` about once a second;
   - connect again with the already used ticket → `403`.
   It prints one line per case and exits `1` if any case fails.

## Rules

- Read-only: no payments, no calls to `api.monobank.ua`, no changes in Render, Vercel or Neon.
- One demo account per run, reuse its cookie: "Try demo" allows 5 per hour per IP.
- Do not run the per-IP connection limit test (25 connections): it uses up the demo limit.
  It is needed only after a hosting change, see `docs/security/threat-model.md`, section 7.
- Never print cookies, tickets or any secret values in the report.

## Report

A table: check | result (status code or what was seen) | ✅ / ❌.
Then one line: "Production OK" or the list of failed checks with the likely cause.
