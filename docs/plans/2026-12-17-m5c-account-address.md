# M5c: Account deletion and address change

> **For agents:** `task-planner` cuts the tasks into GitHub issues; each `### Task` is done by `dev-agent` in its own worktree, then by `review-agent` and `qa-agent`, see `docs/process/task-workflow.md`. Steps are `- [ ]` checklists. Before coding, use the `ponytail` skill. A task’s `Blocked by` and `Labels` lines are copied into the issue as is. The coordinator runs tasks with 🔒 in the heading on Opus.

**Goal:** a registered user can delete their account, and can change the delivery address of an order until they pay for it.

**Start when:** milestone M5b is finished. M5b brings CI and the migration that this milestone builds on.

**Owner’s decisions (2026-12-17):**

- An account is deleted for good, with all its data. Payments run in test mode, so no payment history has to be kept.
- The address can change only while the order is unpaid. A paid order before takeoff is cancelled with a full refund and ordered again. There are no surcharges and no partial refunds.
- The ordinary button comes first. The AI agent in M6 calls the same server function.

**Tech stack:** FastAPI, SQLAlchemy async, PostgreSQL 17, Alembic, Next 16, CSS Modules, Playwright.

**Spec:** none. This plan is the whole description. The code was read at `9af167a` (`origin/main`, 2026-12-17).

## Order of work

| Task | What | Blocked by |
| --- | --- | --- |
| 1 | Mockups: delete account, change address | none |
| 2 | 🔒 Delete account: API | none |
| 3 | Delete account: screen | Tasks 1, 2 |
| 4 | 🔒 Change address: API, order version, WebSocket | none |
| 5 | Change address: screen | Tasks 1, 4 |
| 6 | Threat model, documents, production check | Tasks 3, 5 |

Tasks 1, 2 and 4 can run in parallel.

## Global Constraints

- Everything stays free. No new npm or Python packages.
- Payments stay in mono’s test mode. Agents never call the real mono API.
- Every change of an order happens under its row lock, as `own(..., lock=True)` does today.
- Never copy, read or print `.env*` files. Do not touch the `dronex-*` containers, `docker compose`, ports 3000/8000 or the `dronex` database.
- Checks before the PR: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, `npm run test:e2e`. CI must be green.
- Only Task 4 adds an Alembic migration. Take the next free number when you start.
- Every new screen state works in both themes at 375 px. Colours and font come only from `docs/design/README.md`.

## Review Focus

1. The user deletes the account in one tab while a payment starts in another. The result is either a deleted account or a 409, never a paid order that vanishes → test in Task 2.
2. A lost or late mono webhook arrives for a deleted account. The API answers as usual and nothing is created → test in Task 2.
3. The address changes in one tab while the other tab still shows the old price. Paying from the old tab is refused, so nobody pays a price they did not see → test in Task 4.
4. The address change arrives while mono is already taking the money. It is refused → test in Task 4.
5. Another user’s order id gives 404, the same as an unknown id → test in Task 4.

## Tasks

### Task 1: Mockups for account deletion and address change

**Blocked by:** —

**Labels:** type:design, needs-design

**Goal:** the owner approves how the new states look before they are built.

**Files:**

- Create: `docs/design/m5c/index.html`, `docs/design/m5c/notes.md`

**Steps:**

- [ ] Delete account, on `/profile/edit`: a quiet “Delete account” action at the bottom; a dialog with what will be deleted, a password field, and the buttons “Delete account” and “Keep account”. States: wrong password, refused because of a delivery or a payment, busy.
- [ ] Change address, in the payment sheet: a “Deliver to” row with the address and “Change”. Pressing it shows the address field, then the old and the new price and flight time, and “Save address”. States: out of the delivery area, busy, changed in another tab.
- [ ] Live map before takeoff: one line under “Cancel order”: “Need another address? Cancel for a full refund and order again.”
- [ ] Use the existing components: `BottomSheet`, `ConfirmDialog`, `TextField`, `AddressField`, `Button`.

**Acceptance criteria:**

- [ ] Every state above is shown in the dark and in the light theme at 375 px
- [ ] Only tokens from `docs/design/README.md` are used
- [ ] `notes.md` lists the exact texts of all states
- [ ] The owner approved the mockups (`design:approved`)

**How to verify:** open `docs/design/m5c/index.html`.

### Task 2: 🔒 Delete account: API

**Blocked by:** —

**Labels:** type:feature, security

**Goal:** `POST /api/me/delete` removes the user and everything that belongs to them, after checking the password.

**Context.** Every table with user data already has a foreign key to `users.id` with `ON DELETE CASCADE`, and `realtime.tick()` already closes sockets whose session is gone. `routers/me.py` has the password check and its attempt limit (`CURRENT_PASSWORD`).

**Files:**

- Modify: `backend/app/routers/me.py`, `backend/tests/test_me.py`, `backend/tests/test_mono.py`, `src/api/schema.d.ts` (only through `npm run gen:api`)

**Steps:**

- [ ] Failing tests first.
- [ ] `POST /api/me/delete` with `{"currentPassword": "…"}`. Answer 204, and clear the session cookie the same way as logout does.
- [ ] Order of checks: demo account → 403 with the code `demo_account`; password, through the existing `CURRENT_PASSWORD` limit → 400 on the field `currentPassword`; then the orders.
- [ ] Verify the password before taking any lock: Argon2 is slow.
- [ ] Lock the user row with `FOR UPDATE`, then all of the user’s orders with `FOR UPDATE`, and decide on the locked rows.
- [ ] An order in `pending` or `cancelling` → 409 “A payment is still being processed. Try again in a few minutes.”
- [ ] A paid order that is not delivered yet → 409 “You have a delivery on the way. Cancel it or wait until it arrives.”
- [ ] Otherwise delete the user row and let the cascade do the rest. Unpaid, delivered and cancelled orders go with it.

**Acceptance criteria:**

- [ ] After the call no table with a `user_id` column has rows of this user. The test walks `Base.metadata`, so a table added later is covered too
- [ ] The old cookie gets 401, and the same e-mail can sign up again
- [ ] Wrong password: 400, nothing deleted. The sixth wrong try within 15 minutes: 429
- [ ] A demo account gets 403 and stays
- [ ] Orders in `pending`, `cancelling`, waiting for takeoff and in flight each give 409, and nothing is deleted
- [ ] A parallel card payment and deletion end in one of two ways: the account is gone and the payment got 401 or 404, or the order is paid and the deletion got 409. Run the test at least 20 times
- [ ] A signed mono webhook for an invoice of a deleted account gets the usual 200 and creates nothing

**How to verify:**

```bash
cd backend && ~/.local/bin/uv run pytest tests/test_me.py tests/test_mono.py
cd backend && ~/.local/bin/uv run pytest
```

### Task 3: Delete account: screen

**Blocked by:** Task 1, Task 2

**Labels:** type:feature

**Goal:** a registered user deletes the account from `/profile/edit` and lands on the sign-in screen.

**Files:**

- Modify: `src/components/ProfilePage/EditProfilePage.tsx`, its CSS module, `src/components/ConfirmDialog/ConfirmDialog.tsx` (only if it cannot hold a password field), `src/api/profile.ts`, `src/api/index.ts`, `tests/e2e/profile.spec.ts`
- Modify, so the screen knows about demo accounts: `UserOut` in `backend/app/routers/me.py` gets `isDemo`

**Steps:**

- [ ] Failing e2e test first.
- [ ] Build the dialog from the approved mockup. The password lives only in the dialog’s state and is dropped when it closes.
- [ ] Demo accounts do not see the action: they have no password and disappear after a day.
- [ ] After success go to `/sign` and clear everything the client keeps for the session, as sign-out in `SideMenu.tsx` does. The browser’s Back button must not show the profile.

**Acceptance criteria:**

- [ ] e2e: sign up, delete the account, land on `/sign`; signing in with the same data fails
- [ ] e2e: a wrong password shows the error under the field and the dialog stays open
- [ ] e2e: with an order in flight the server’s text is shown
- [ ] A demo account has no “Delete account” action
- [ ] The dialog works with the keyboard: focus moves into it, Esc closes it, and focus returns to the button
- [ ] Screenshots in both themes match the mockup

**How to verify:** `npm run lint && npm run build && npm run test:e2e`

### Task 4: 🔒 Change the address of an unpaid order: API

**Blocked by:** —

**Labels:** type:feature, security

**Goal:** `PATCH /api/orders/{id}/address` moves an unpaid order to another address, and the server works out the new price, route and flight time.

**Context.** `plan()` in `routers/orders.py` already calculates everything from a shop and an address, and it is shared by quote and create. An unpaid order has no discount and no flight plan yet, so nothing else has to change. The WebSocket has no message for a changed order: `realtime._messages` compares only the payment status, the stage and the number of events.

**Files:**

- Create: `backend/app/order_actions.py`, the next Alembic migration
- Modify: `backend/app/models.py`, `backend/app/routers/orders.py`, `backend/app/realtime.py`, `backend/tests/test_orders.py`, `backend/tests/test_pay.py`, `backend/tests/test_mono.py`, `backend/tests/test_realtime.py`, `src/api/schema.d.ts` (only through `npm run gen:api`)

**Steps:**

- [ ] Failing tests first.
- [ ] `orders.version`: integer, not null, default 1. It goes up by one when the content of an order changes: the address now, the takeoff time in M5d. `OrderOut` returns it.
- [ ] `order_actions.change_address(db, user, order_id, address, version)` holds the rule. Move `own()` and `plan()` there from the router, so the M6 agent can use the same code without importing a router.
- [ ] Body: the address as in `OrderIn`, plus the `version` the user saw.
- [ ] Under the order’s row lock: `pending` → 409 “This order is being paid”; any other status than `unpaid` → 409 “Only an unpaid order can change its address”; another version → 409 with the code `order_changed`.
- [ ] The same label and coordinates change nothing and do not raise the version.
- [ ] `PayIn` gets an optional `version`. If it is sent and differs, both payment methods answer 409 with the code `order_changed` and the text “The order has changed. Check the new price.” Nothing is charged and no invoice is created.
- [ ] `realtime`: add the version to the snapshot and send the existing `WsOrder` message when it changes. An order first seen after connecting must not send a false message.

**Acceptance criteria:**

- [ ] The new amount, taxes, route and duration equal those of a fresh order from the same shop to the same address
- [ ] Coordinates outside the service area give 422 on the field `address`, and the order is unchanged
- [ ] `pending`, `paid`, `cancelling` and `cancelled` orders give 409 and stay unchanged
- [ ] Two parallel changes with one version: one succeeds, the other gets `order_changed`
- [ ] Paying with the old version gives 409 for `card` and for `mono`; the mono stand-in receives no invoice request
- [ ] Another user’s order gives 404
- [ ] A second tab of the same user gets one `order` message, and another user gets none
- [ ] The migration goes up on a database that already has orders, and down again

**How to verify:**

```bash
cd backend && ~/.local/bin/uv run pytest
npm run gen:api && git diff --exit-code src/api/schema.d.ts
```

### Task 5: Change the address: screen

**Blocked by:** Task 1, Task 4

**Labels:** type:feature

**Goal:** the user changes the address in the payment sheet, sees the old and the new price, and then pays.

**Files:**

- Modify: `src/components/PaymentSheet/PaymentSheet.tsx`, its CSS module, `src/app/(app)/home/page.tsx`, `src/components/PromoPage/PromoPage.tsx` and `src/components/PaymentResultPage/PaymentResultPage.tsx` (both open the sheet too), `src/components/LiveTrackingPage/LiveTrackingPage.tsx`, `src/api/orders.ts`, `src/api/payments.ts`, `src/api/types.ts`, `src/api/index.ts`, `tests/e2e/payments.spec.ts`
- Move: `src/components/OrderDeliveryPage/AddressField.tsx` to its own folder in `src/components/`, because two screens use it now

**Steps:**

- [ ] Failing e2e tests first.
- [ ] The sheet gets the order by id from the current list. Today `home/page.tsx` keeps a copy of the order in state, and that copy would show the old price.
- [ ] Use `POST /api/orders/quote` for the new price before saving. Saving sends the version.
- [ ] Every payment sends the version. On `order_changed`, reload the order and show the server’s text above the new price. Do not pay again by itself.
- [ ] A selected promo stays selected, and its discount is recalculated from the new amount.
- [ ] Live map before takeoff: add the line from the mockup under “Cancel order”. It is text, not a new action.

**Acceptance criteria:**

- [ ] e2e: change the address, see the new total, pay with the demo card; the transaction has the new total
- [ ] e2e: two pages of one user; the address changes in the first, the second shows the new price without a reload
- [ ] e2e: with the WebSocket blocked, paying from the old page shows “The order has changed” and charges nothing
- [ ] An address out of the area shows the same error as on the order screen
- [ ] The order screen still works after `AddressField` moved
- [ ] Screenshots in both themes match the mockup

**How to verify:** `npm run lint && npm run build && npm run test:e2e`

### Task 6: Threat model, documents and production check

**Blocked by:** Task 3, Task 5

**Labels:** type:chore, documentation

**Goal:** the documents describe the new actions, and both work in production.

**Files:**

- Create: `docs/handover/m5c.md`
- Modify: `docs/security/threat-model.md`, `docs/spec/roadmap.md`, `README.md`, `CLAUDE.md` (the list of backend modules)

**Steps:**

- [ ] Threat model: a stolen session trying to delete the account (password and limit), paying a price the user did not see (version), what stays after deletion (hashed attempt rows for a day, mono’s own records).
- [ ] Roadmap: mark M5c as done and link its handover.
- [ ] After the deploy, the coordinator checks production with the `prod-check` skill. Then, with a throwaway account: change an address, and delete the account.

**Acceptance criteria:**

- [ ] The handover lists what was checked in production and what was not
- [ ] The threat model names the tests that cover the new rules
- [ ] The throwaway account is gone from production

**How to verify:** read the handover next to the merged PRs.

## Not in this milestone

Do not create issues for these.

- **Changing the address of a paid order**, with a surcharge or a partial refund: the owner decided against it.
- **A grace period or restoring a deleted account:** deletion is final.
- **Exporting personal data:** not requested.
- **Changing the address through the chat:** M6.
