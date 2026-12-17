# M5c: delete account and change address (mockups, #199)

Open `index.html`: 15 screens, each in dark and light at 375 px. Tokens only from `docs/design/README.md`.

## Decisions

- **Delete account** is a quiet underlined `link`-colour text button under "Save changes" (not a red button), so it is not hit by accident. The dialog is the existing `ConfirmDialog`; it needs a children slot for a body list, a password field and an inline refusal block (Task 3: "only if it cannot hold a password field").
- The password is a `TextField` (password type, eye toggle as in sign-in). "Delete account" is the primary red button, inactive (gray) until something is typed.
- Server refusals (409) are shown in a bordered block above the password field in `link` colour, because they concern the account, not the password. A wrong password (400) is shown under the field with the invalid border. The dialog stays open in all cases.
- **Change address** lives in the same `PaymentSheet`: a "Deliver to" card with a 2-line clamp and a 44x44 "Change" link. "Change" swaps the sheet content to "Delivery address" (`AddressField` with suggestions); choosing a suggestion shows an old/new comparison (delivery, taxes, flight time, total) and "Save address". "Keep current address" goes back without saving.
- "Changed in another tab" is a banner at the top of the payment sheet; the sheet already shows the new price, so the user presses Pay again. Nothing is saved from the failed attempt.
- Live map: one muted 14 px line under "Cancel order", only while cancelling is possible (before takeoff).

## Exact texts

Delete account (`/profile/edit`)

| Where | Text |
|---|---|
| Action | Delete account |
| Dialog title | Delete your account? |
| Dialog body | This permanently deletes: / Your profile and saved cards / All orders, receipts and flight history / Notifications and assistant chats / This can't be undone. |
| Field placeholder | Enter your password |
| Buttons | Delete account / Keep account |
| Busy | Deleting… (button spinner; field and Keep account disabled) |
| Wrong password (under the field) | Wrong password |
| Delivery on the way (block) | You have a delivery on the way. Cancel it or wait until it arrives. |
| Payment processing (block) | A payment is still being processed. Try again in a few minutes. |

Change address (payment sheet)

| Where | Text |
|---|---|
| Row | Deliver to / `<address>` / Change |
| Sheet title after Change | Delivery address |
| Field placeholder | Enter delivery address |
| Comparison | columns Now / New; rows Delivery, Taxes, Flight time, Total (e.g. $22.00 to $26.00, 9 min to 14 min) |
| Buttons | Save address / Keep current address |
| Busy | Saving… |
| Out of area | We don't deliver to this address yet. / Choose an address south of Houston St (second line is the existing one) |
| Changed in another tab (banner) | The order has changed. Check the new price. |

Live map before takeoff: Need another address? Cancel for a full refund and order again.

## Components

Reuse: `BottomSheet`, `ConfirmDialog`, `TextField`, `AddressField` (from `OrderDeliveryPage`), `Button` (primary, ghost, danger), `Spinner`.
Add: a "Deliver to" row and the old/new comparison table (inside `PaymentSheet`), a banner for the changed order; `ConfirmDialog` gets a children slot.

## Open questions for the owner

1. The out-of-area text is a placeholder: should it match the order screen's server text exactly?
2. Should "Delete account" be hidden for demo accounts (the plan says yes), or shown disabled with an explanation?
3. The comparison shows delivery, taxes, flight time and total. Is that the right amount of detail?
4. Focus states (screens 3 and 9) use the existing 2 px `link` ring.

## Update after build (#203)

The address field wraps a long value to two lines (a growing textarea), replacing the m2 "long value (ellipsis)" state.
