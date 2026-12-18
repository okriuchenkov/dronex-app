# Handover: milestone M5c (account deletion and address change)

State as of 2026-12-18: all the M5c code is in `main` (`95de758`). Open ends are in section 5. Plan:
[`docs/plans/2026-12-17-m5c-account-address.md`](../plans/2026-12-17-m5c-account-address.md), threat model:
[`docs/security/threat-model.md`](../security/threat-model.md) ("Account deletion and address change (M5c)"), previous
milestone: [`m5.md`](m5.md).

Why: a registered user can leave and take all their data with them, and can fix a wrong delivery address of an order that
is not paid yet. The plain buttons come first; the M6 agent will call the same server functions (`app/order_actions.py`).

## 1. What was done

| Task | PR | Result |
|---|---|---|
| #199 M5c.1 | #205 | Mockups (design-agent) for both features: `docs/design/m5c/` |
| #200 M5c.2 🔒 | #206 | `POST /api/me/delete`: password check, limit, demo `403`, `409` while money or a drone moves, the cascade |
| #202 M5c.4 🔒 | #207 | `PATCH /api/orders/{id}/address`, `orders.version` (migration `0013`), `PayIn.version`, `order` WebSocket message, `app/order_actions.py` |
| #201 M5c.3 | #209 | "Delete account" link on the profile edit screen, the dialog, the server texts shown as sent |
| #203 M5c.5 | #210 | "Deliver to" row in the payment sheet, the Now/New comparison, the "order changed" banner, the line under Cancel order |
| #204 M5c.6 | this PR | Threat model, `CLAUDE.md`, README, roadmap, this handover, production check |

## 2. API

- `POST /api/me/delete` with `{currentPassword}` → `204` and the cookie cleared. `400` wrong password (field `currentPassword`),
  `429` after 5 wrong tries in 15 minutes (the `CURRENT_PASSWORD` rule, shared with the e-mail change), `403` `demo_account`,
  `409` while a payment or refund is at work or a delivery is on the way.
- `PATCH /api/orders/{id}/address` with `{label, lng, lat, version}` → the order. `404` for a foreign or unknown order,
  `422` outside the service area or a blank label, `409` for a paid, pending or cancelled order, `409` `order_changed` for a
  stale `version`. The server prices the new address like a new order (no discount before payment); a real change adds 1
  to `version`.
- `PayIn.version` (card and mono): the order's `version` the sheet shows. A stale one gives `409` `order_changed` before anything
  is charged or any invoice is created. It is optional on the server, so the payment sheet always sends it.
- `OrderOut.version` and `OrderOut.etaMinutes` (flight time of the current address, rounded like the quote's); `UserOut.isDemo`
  (the profile hides the delete action for a demo account).
- WebSocket: an address change sends one `order` message to every tab of the user.

## 3. Migration

`0013_order_version`: `orders.version integer not null default 1`. Down drops the column
(`test_orders.py::test_migration_0013_up_and_down_with_orders`). Applied in production with the deploy of `54f421a`.

## 4. Decisions and deviations

- **Lock order of the deletion.** The user row `FOR UPDATE`, then all the user's orders `FOR UPDATE NOWAIT`; SQLSTATE `55P03`
  becomes `409`. The plan said "orders first, then the user row". That deadlocked in the race test (`DeadlockDetectedError`):
  a card payment holds its order lock and then needs `FOR KEY SHARE` on the user row for its new `payments` row. With `NOWAIT`
  the deletion never waits while it holds the user row. Found by review of #206.
- **Same address before the version check.** An address equal to the current one answers `200` with the current order and
  version before `same_version` runs, so a double-submitted Save is harmless instead of a `409` (coordinator's rework of #207).
  A pending order returns early in `pay_mono`, which is safe: its address cannot change.
- **The Houston hint stays.** "Choose an address south of Houston St" remains under the out-of-area error on the order and address
  screens, as the mockup says. The coordinator had decided to drop it after the mockup review (#199), wrongly thinking the code
  had no such rule, and the first version of #210 followed that. QA caught it, the coordinator corrected the decision (comment
  on #199), and #210 restored the hint.
- **The address field wraps.** The chosen address no longer cuts off on one line (mockup 11); the suggestion list hides after a pick.
- **Sticky banner, scroll to Pay.** After `order_changed` the banner sticks to the top of the payment sheet and the sheet scrolls
  the Pay button into view, so the new price on the button is visible (QA bug 1 of #210; screenshots `address-order-changed-*`).
- The "Now" flight time of the comparison comes from `OrderOut.etaMinutes`, not from a lookup by label.

- **#208 fixed (PR #213).** A foreign-key violation on a constraint that points at `users` (matched by name, `USER_FKS` is
  derived from `Base.metadata`) now answers `401` "Sign in again" (`app/errors.py`, `user_gone`); other integrity errors stay a
  logged `500`. An account deleted in the middle of an assistant turn ends the stream with an `error` event and no traceback.
  One lock order for every path: the `users` row first, then `sessions`. The realtime ticket takes `FOR KEY SHARE` on `users`,
  then `FOR SHARE` on its session; `start_session` (login, sign-up, demo, reset confirm) takes `FOR KEY SHARE` on `users` before
  it touches `sessions`; the deletion and the e-mail change take `users FOR UPDATE`, then sessions. Tests:
  `test_me.py::test_inserts_for_an_account_deleted_mid_request_are_401`, `test_user_fks_are_the_database_ones`,
  `test_boundaries.py::test_unhandled_error_is_500_json_without_details`,
  `test_assistant_api.py::test_account_deleted_mid_turn_ends_with_error_event`, `test_ticket_racing_deletion_is_200_or_401_never_500`,
  `test_login_racing_deletion_is_200_or_401_never_500`.
- **#211 fixed (PR #214).** While the "order changed" banner shows, the payment form's buttons, links and inputs get
  `scroll-margin-top: 72px`, so on a 375x667 screen keyboard focus is never hidden under the sticky banner. The new e2e test
  runs at 375x667.
- **Red CI on `main`, `c83f45a` (#210) to `95de758`.** The cause was a test race, not a product bug: `page.screenshot()` defaults
  to `caret: 'hide'`, which wrote `caret-color: transparent` into the inputs before React hydrated. That made a hydration
  mismatch, the Next.js dev-tools badge appeared, and `getByRole('button', {name: 'Next'})` matched it too. The fix: `shot()`
  passes `caret: 'initial'` and the "Next" locators use `exact: true`. Lesson: in e2e, role names that could collide with the
  dev overlay must be exact.

## 5. Open ends

No open issues are left. Fixed after the first merge: [#208](https://github.com/okriuchenkov/dronex-app/issues/208), PR #213 (`72485b5`), and [#211](https://github.com/okriuchenkov/dronex-app/issues/211), PR #214 (`95de758`). Both are described in section 4.

- A password-reset confirm locks its `password_resets` row, then the user; a deletion locks the user, then cascades into
  `password_resets`. If one person confirms a reset and deletes the account at the same instant, one request can get a `500`.
  Nothing is lost, so it has no issue.
- No e2e for a deletion that races a payment: the backend test `test_delete_races_card_payment` covers it.
- What stays after a deletion: hashed `attempts` rows for a day, and mono's own records of the test-mode invoices.

## 6. Production check

The production check below was made on 2026-12-17, when production ran `c83f45a`.

**The `prod-check` skill, all passed:** the site and `/api/health` answer 200; the production SHA equals `origin/main`; the
CSP `connect-src` allows the `wss:` API; the API without the site gives `403`; a forged mono webhook gives `400`; "Try demo"
gives `201` and its orders carry `uahPerUsd`, `version` and `etaMinutes`; `/api/me` returns `isDemo: true` for a demo
account; WebSocket: no ticket `403`, a foreign `Origin` `403`, 6 `tick` in 6 s, a reused ticket `403`.

**Address change, on an unpaid order of a demo account:**

| Request | Answer |
|---|---|
| Quote for 1 Battery Park Plaza | 6.45 + 0.57 tax, 4 min |
| `PATCH` that address with `version` 1 | `200`: the same amount, taxes and minutes as the quote, `version` 2 |
| The same address again with `version` 1 | `200`, `version` 2, nothing changed |
| Another address with `version` 1 | `409` `order_changed` |
| An address outside the area | `422` "We don't deliver there yet" on `address` |
| Card payment with the stale `version` 1 | `409` `order_changed`; the order stays `awaiting_payment` at the new price, nothing is charged |

**Account deletion:** deleting a demo account gives `403` `demo_account`. The owner checked a real account by hand on
2026-12-17: they registered a throwaway account and deleted it through Edit Profile, "Delete account", with the password.
They landed on the sign-in screen, and the old login no longer works, so the account is gone.

**Later fixes.** #213 (`72485b5`, backend) was deployed to Render and confirmed by the owner. #214 (`95de758`) changed only
CSS and tests, so it reached production through Vercel's automatic deploy; it has no backend change.
