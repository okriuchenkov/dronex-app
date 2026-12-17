# M5b: CI and reliability fixes

> **For agents:** `task-planner` cuts the tasks into GitHub issues; each `### Task` is done by `dev-agent` in its own worktree, then by `review-agent` and `qa-agent`, see `docs/process/task-workflow.md`. Steps are `- [ ]` checklists. Before coding, use the `ponytail` skill. A task’s `Blocked by` and `Labels` lines are copied into the issue as is. The coordinator runs tasks with 🔒 in the heading on Opus.

**Goal:** every pull request is checked by GitHub Actions before it can be merged, and three known reliability gaps are closed: missed mono refunds, duplicate orders, and a live map that freezes silently.

**Owner’s decision (2026-12-17):** GitHub Actions come back. They were dropped on 2026-12-15 because of billing on a private repository. The repository has been public since 2026-12-16, and standard GitHub-hosted runners are free for public repositories. This replaces every earlier “no GitHub Actions” line in the repository.

**Tech stack:** GitHub Actions, PostgreSQL 17 and Mailpit as service containers, pytest, Playwright, FastAPI, SQLAlchemy async, Next 16.

**Spec:** none. This plan is the whole description. The code was read at `9af167a` (`origin/main`, 2026-12-17).

## Order of work

| Task | What | Blocked by | Can start |
| --- | --- | --- | --- |
| 1 | CI workflow | none | Now |
| 2 | 🔒 Missed mono refunds | none | Now, parallel with 1 and 3 |
| 3 | One order per checkout | none | Now, parallel with 1 and 2 |
| 4 | Live map without ticks | none | Now, parallel with 1, 2 and 3 |
| 5 | Rules and documentation | Task 1 | After the first green run |
| 6 | Merge gate on `main` | Task 1, Task 5 | Coordinator, with the owner’s yes |

## Global Constraints

- Everything stays free: standard `ubuntu-latest` runners only, no larger runners, no paid services.
- No repository secrets in CI. Tests never call Google, mono, Resend or Mapbox, so no real key is needed.
- No new npm or Python packages.
- Checks before the PR stay local as well: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, `npm run test:e2e`. Their output goes in the PR.
- Never copy, read or print `.env*` files. Do not touch the `dronex-*` containers, `docker compose`, ports 3000/8000 or the `dronex` database.
- Payments stay in mono’s test mode. Agents never call the real mono API.
- Only Task 3 adds an Alembic migration. Take the next free number when you start (0012 at `9af167a`).

## Review Focus

1. mono refunded a paid order, but the webhook was lost or the API died before its commit. The order ends as cancelled with exactly one refund row → test in Task 2.
2. mono made a partial refund from the merchant page. The order is **not** cancelled → test in Task 2.
3. The answer to `POST /api/orders` is lost and the user presses Confirm again. There is one order, not two → test in Task 3.
4. Another user sends the same idempotency key. They get their own order, never someone else’s → test in Task 3.
5. The WebSocket is open but silent for 5 seconds. Polling starts and the user sees a notice → test in Task 4.

## Tasks

### Task 1: CI workflow on every pull request

**Blocked by:** —

**Labels:** type:chore

**Goal:** every PR and every push to `main` runs pytest, lint, build and e2e in GitHub Actions, with no secrets.

**Files:**

- Create: `.github/workflows/ci.yml`
- Modify, only if a test fails on a clean Linux runner: that test or its helper

**Steps:**

- [ ] Create the workflow below. It passes `actionlint`, but it has never run on GitHub. Actions are pinned by commit because `setup-uv` has no moving `v10` tag.
- [ ] Open the PR. The PR’s own run is the trial run.
- [ ] If the jobs end in a few seconds without running any step, it is the old billing problem. Put the run’s annotation text in the issue, move the task to Blocked and stop. Tasks 5 and 6 then wait too.
- [ ] Fix what differs on a clean Linux runner: UTC time zone, case-sensitive paths, no `backend/.env`. Do not weaken or skip a test to get a green run.
- [ ] Make the two known flaky e2e tests stable: `tests/e2e/waking.spec.ts:51` and `tests/e2e/password-reset.spec.ts:17`. They sometimes fail and pass on a re-run (`docs/handover/m5.md`, section 3). Find the cause and fix it. Do not turn on Playwright retries: after Task 6 one flaky test blocks every merge.
- [ ] Prove that the gate works: push one commit with a failing assertion, see `backend` turn red, then revert it. Link both runs in the PR.

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

env:
  # Throwaway database of this run, not a secret. Tests create their own databases on this server.
  DATABASE_URL: postgresql+asyncpg://postgres:postgres@localhost:5432/postgres

jobs:
  backend:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    services:
      db:
        image: postgres:17
        env:
          POSTGRES_PASSWORD: postgres
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres"
          --health-interval 2s --health-timeout 5s --health-retries 20
    defaults:
      run:
        working-directory: backend
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - run: uv sync --locked
      - run: uv run pytest

  web:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    services:
      db:
        image: postgres:17
        env:
          POSTGRES_PASSWORD: postgres
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres"
          --health-interval 2s --health-timeout 5s --health-retries 20
      mail:
        image: axllent/mailpit
        ports: ["1025:1025", "8025:8025"]
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
        with:
          node-version: 24
          cache: npm
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
      - run: npm ci
      - run: npm run lint
      - run: npm run build
      - run: uv sync --locked --directory backend
      - run: npx playwright install --with-deps chromium
      - run: npm run test:e2e
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: failure()
        with:
          name: test-results
          path: test-results/
          retention-days: 7
```

**Acceptance criteria:**

- [ ] The PR shows two checks, `backend` and `web`, both green
- [ ] The log of `web` shows lint, build and the whole e2e suite, with no test newly skipped
- [ ] A linked run shows `backend` red on a deliberately failing assertion, and that commit is reverted
- [ ] The workflow uses no `secrets.*` and has only `contents: read`
- [ ] The duration of both jobs is written in the PR
- [ ] `web` is green three times in a row on the same commit, with no retries and no skipped tests

**How to verify:** `gh pr checks <PR>` and `gh run view <run id> --log`.

### Task 2: 🔒 Find mono refunds that the webhook did not bring

**Blocked by:** —

**Labels:** type:feature, security

**Goal:** an order whose payment mono has fully refunded becomes cancelled even when the webhook is lost or the API dies in the middle of a cancel.

**Context.** `payments.reconcile()` asks mono only about orders in `pending` and `cancelling`. Two cases stay unnoticed:

- The payment is reversed from mono’s merchant page and the webhook is lost. The order stays `paid`.
- `cancel()` in `backend/app/routers/orders.py` calls mono first and commits after. If the API dies in between, mono refunds the money, but our refund row and the `cancelling` status are never written. If mono keeps the invoice status `success`, even a webhook does not help: `apply_mono` looks for our refund’s `extRef`, and there is no such row.

**Files:**

- Modify: `backend/app/payments.py`, `backend/tests/test_mono.py`

**Steps:**

- [ ] Failing tests first, with the existing `FakeMono`, `paid()`, `invoice()` and `clock`.
- [ ] `reconcile()` also selects mono payments with status `success` whose order is `paid`, with `paid_at` in the last 24 hours and `updated_at` at least 10 minutes ago. `refresh()` already touches `updated_at`, so no new column is needed. The existing 60-second rule for `pending` and `cancelling` stays.
- [ ] `apply_mono()`: when there is no refund row of ours, a `cancelList` item with status `success` and an `amount` equal to the payment’s `amount_uah_kop` counts as a full refund. A smaller or missing amount changes nothing.
- [ ] Leave `cancel()` as it is. The wider check covers the crash without a second commit in the cancel path.

**Acceptance criteria:**

- [ ] Paid, then mono answers `reversed`, no webhook: after `reconcile()` the order is `cancelled`, there is one refund row with status `success`, and the payment is `reversed`
- [ ] Paid, then mono answers `success` with a full-amount `cancelList` item and an unknown `extRef`: same result
- [ ] The same item with a smaller amount: the order stays `paid` and there is no refund row
- [ ] A signed `reversed` webhook for a paid order without our cancel gives the same result. This has no test today
- [ ] Running `reconcile()` again, or receiving the webhook later, adds no second refund
- [ ] A paid order is not asked about more often than every 10 minutes, and not at all 24 hours after payment
- [ ] All existing tests in `test_mono.py` pass unchanged

**How to verify:**

```bash
cd backend && ~/.local/bin/uv run pytest tests/test_mono.py tests/test_payments.py
cd backend && ~/.local/bin/uv run pytest
```

### Task 3: One order per checkout (idempotency key)

**Blocked by:** —

**Labels:** type:feature

**Goal:** pressing Confirm again after a lost answer returns the order that already exists instead of creating a second one.

**Context.** The Confirm button is disabled while the request runs, and the client never repeats a POST by itself. A duplicate appears only when the server created the order but the answer was lost, and the user presses Confirm again.

**Files:**

- Create: the next Alembic migration in `backend/migrations/versions/`
- Modify: `backend/app/models.py`, `backend/app/routers/orders.py`, `backend/tests/test_orders.py`, `src/api/http.ts`, `src/api/delivery.ts`, `src/api/schema.d.ts` (only through `npm run gen:api`), `src/components/OrderDeliveryPage/OrderDeliveryPage.tsx`, `tests/e2e/order-delivery.spec.ts`

**Steps:**

- [ ] Failing tests first.
- [ ] `orders.idempotency_key`: nullable UUID, with a unique constraint on `(user_id, idempotency_key)`. Old rows and calls without the header keep working.
- [ ] `POST /api/orders` reads an optional `Idempotency-Key` header as a UUID. A malformed value gets 422.
- [ ] The same user with the same key, shop and coordinates gets the existing order in the usual 201 answer. The same key with another shop or address gets 409 “This order was already created with other details”.
- [ ] Two parallel requests: let the unique constraint decide. Insert inside `db.begin_nested()`, and on `IntegrityError` read the existing order. A full `rollback()` would expire `user` and break the async session.
- [ ] The page makes one `crypto.randomUUID()` per checkout, keeps it when Confirm fails, and makes a new one when the shop or the address changes.

**Acceptance criteria:**

- [ ] Two sequential POSTs with one key return the same order id, and the database has one order
- [ ] Two parallel POSTs with one key give the same result, with no 500
- [ ] The same key from another user creates that user’s own order
- [ ] The same key with another address gets 409
- [ ] Without the header, two POSTs create two orders, as today
- [ ] e2e: the first answer is dropped after the server created the order (`page.route` with `route.fetch()`, then a 502). The user presses Confirm again and lands on home, and the API lists one order
- [ ] The migration goes up on a database that already has orders, and down again

**How to verify:**

```bash
cd backend && ~/.local/bin/uv run pytest
npm run lint && npm run build && npm run test:e2e
```

### Task 4: Live map keeps going when the WebSocket is silent

**Blocked by:** —

**Labels:** type:feature

**Goal:** when ticks stop but the socket stays open, the map falls back to polling, and the user sees that the data may be old.

**Context.** If PostgreSQL is down, the broadcast in `backend/app/realtime.py` fails every second, but sockets stay open. `src/api/tracking.ts` polls only while `isOpen()` is false, so the map freezes without a word.

**Files:**

- Modify: `src/api/tracking.ts`, `src/components/LiveTrackingPage/LiveTrackingPage.tsx`, `src/components/LiveTrackingPage/LiveTrackingPage.module.css`, `tests/e2e/realtime.spec.ts`

**Steps:**

- [ ] Failing e2e test first: `page.routeWebSocket`, connected to the server, stops forwarding messages after the first tick.
- [ ] `tracking.ts`: poll every 2 seconds when the socket is closed, or when it is open and no tick came for 5 seconds. While the socket is closed, keep moving the last-tick time to now, so a fresh reconnect gets its 5 seconds. Otherwise the existing test “a dropped WebSocket” may become flaky.
- [ ] Report staleness to the page when neither a tick nor a successful answer came for 5 seconds. Clear it on the next one, and when the order is delivered.
- [ ] The page shows one line in the status panel with `role="status"`: “No live updates. Trying again…”. Colours and font come only from `docs/design/README.md`. No new screen, so no mockup is needed.

**Acceptance criteria:**

- [ ] Socket open, ticks stopped, API healthy: polling starts within about 7 seconds, the position keeps moving, and the notice is not shown
- [ ] Ticks stopped and `/tracking` answers 500: the notice appears, and the last position and ETA stay on the screen
- [ ] When ticks return, the notice goes away and polling stops
- [ ] A delivered order never shows the notice
- [ ] The existing tests in `realtime.spec.ts` pass unchanged
- [ ] Screenshots of the notice in dark and light themes at 375 px are in `test-results/screens/`

**How to verify:**

```bash
npm run lint && npm run build && npm run test:e2e
```

### Task 5: Project rules and documentation say that CI is the gate

**Blocked by:** Task 1

**Labels:** type:chore, documentation

**Goal:** no current document or agent instruction says that GitHub Actions are not used.

**Files:**

- Modify: `CLAUDE.md`, `README.md`, `docs/process/task-workflow.md`, `docs/spec/roadmap.md`, `docs/adr/0002-backend-fastapi-same-origin.md`, `.claude/agents/pm/dev-agent.md`, `.claude/agents/pm/review-agent.md`, `.claude/agents/pm/qa-agent.md`

**Steps:**

- [ ] Write the new rule: local checks before the PR stay. After the push, dev-agent waits for green `backend` and `web` (`gh pr checks <PR> --watch`) before In Review. The coordinator merges only with both checks green.
- [ ] ADR 0002: keep the old line and mark it as replaced on 2026-12-17, with the reason (the repository is public, so runners are free).
- [ ] README: a CI status badge and one sentence on what CI runs.
- [ ] Roadmap: replace the closing “CI in GitHub Actions is not used” line and mark M5b as done.
- [ ] Do not edit old handovers, specs and plans. They are history.

**Acceptance criteria:**

- [ ] `git grep -n -i "actions are not used\|do not use GitHub Actions\|no GitHub Actions\|Actions is not used"` finds matches only in `docs/handover/`, old files of `docs/spec/` and `docs/plans/`, and the marked line of ADR 0002
- [ ] The badge in the README is green and opens the workflow
- [ ] The three agent files and `task-workflow.md` state the same rule

**How to verify:** the `git grep` above, and the README on GitHub.

### Task 6: Merge gate on `main`

**Blocked by:** Task 1, Task 5

**Labels:** type:rollout, owner

**Goal:** GitHub itself refuses to merge a PR into `main` without green `backend` and `web`.

This changes repository settings, so the coordinator does it after the owner’s explicit yes. Agents skip it.

**Steps:**

- [ ] Merge `main` into every open PR that was created before Task 1. Without that, its checks never start and the gate blocks it.
- [ ] Create a ruleset for the default branch: a PR is required with 0 approvals, `backend` and `web` are required, force-push and deletion are blocked. Compare the body with GitHub’s current ruleset documentation first: it has not been tried.
- [ ] Do not require branches to be up to date with `main`. With three agents in parallel, every merge would restart everyone’s checks.

```bash
gh api -X POST repos/okriuchenkov/dronex-app/rulesets --input - <<'JSON'
{
  "name": "main",
  "target": "branch",
  "enforcement": "active",
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": false,
      "require_code_owner_review": false,
      "require_last_push_approval": false,
      "required_review_thread_resolution": false}},
    {"type": "required_status_checks", "parameters": {
      "strict_required_status_checks_policy": false,
      "required_status_checks": [{"context": "backend"}, {"context": "web"}]}}
  ]
}
JSON
```

**Acceptance criteria:**

- [ ] `gh api repos/okriuchenkov/dronex-app/rulesets` shows the active ruleset
- [ ] While the checks of a PR are running, `gh pr merge` is refused. With both green it works
- [ ] Vercel and Render still deploy after a merge to `main`

**How to verify:** the next ordinary PR, before and after its checks finish.

## Not in this milestone

Do not create issues for these. They have their own plans and start later, in this order.

- **M5 deployment and the real-model check:** done on 2026-12-17 (#169).
- **Deleting an account and changing the address:** milestone M5c.
- **Drone fleet:** milestone M5d.
- **Order agent, LangGraph, RAG:** milestone M6.
- **Evaluation, tracing, load test, demo video:** milestone M7.
