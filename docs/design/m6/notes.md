# M6: confirmation card and sources line (mockups, #229)

Open `index.html`: 24 screens, each in dark and light at 375 px. Tokens only from `docs/design/README.md`; shop icons from `public/`. The chat itself (header, bubbles, input, "Answers by Google Gemini" line) is the approved M5 chat, unchanged.

## Screens (numbers match the captions)

Address card: 1 waiting for the button · 2 with the waiting line (no free drone) · 3 long values · 4 last-minute countdown · 5 keyboard focus · 6 busy · 7 done · 8 kept · 9 the order changed meanwhile · 10 expired.

Cancel card: 11 one order · 12 three orders with a refund each and the sum · 13 busy (with the countdown) · 14 one order done · 15 one mono order, refund being processed · 16 three done · 17 partly done, with a reason for the refused order · 18 one order refused · 19 kept · 20 expired · 21 failed.

Chat: 22 "yes" typed while a card waits · 23 answer from the rules, one section · 24 two sections, and an answer the rules do not cover (no line).

## Decisions

- **The card is not a bubble.** It takes the full width of the message column (351 px) and has no avatar, a border and a 20 px radius. It is the server's text, not the model's words, and three orders with amounts need the width. The model's own short bubble stays above it.
- **One layout for every state.** The title and the body (order, addresses, table, refunds) are written once by the server and never change. Only the footer changes: buttons while pending, one result block afterwards. So the title is a neutral name ("Address change", "Cancel order", "Cancel 3 orders"), not a question.
- **Only the button confirms.** Each pending card has the line "Only a button confirms this. Writing “yes” in the chat does nothing." above the buttons. Screen 22 shows the chat after "yes": the card still waits, and the assistant points at the button. The input stays active while a card waits.
- **Buttons:** the primary red button names the action ("Change address", "Cancel order", "Cancel 3 orders"); the second one is always "Keep as is", an outlined button of the same size (48 px high), so the safe answer is as easy to hit as the action. Stacked, as in `ConfirmDialog`.
- **Busy:** both buttons become inactive (gray, as the owner decided for inactive buttons); the first shows the red spinner and "Changing…" or "Cancelling…". The countdown, if shown, stays.
- **Address card body** follows the address-change preview of M5c: "From" / "To" and the same Now / New table, with the rows the plan asks for (flight time, total). The M5d waiting line sits under the table and above the buttons, with the same two sentences, only when the new quote has `takeoffInMinutes`.
- **Cancel card body:** one row per order (shop icon, shop, tracking number, "Refund" and the amount). With several orders, a "Total refund" row under them.
- **Results:** an icon and text, never a colour alone. Green check = done; red-token alert = refused, partly done or failed; neutral dash = kept or expired. In a card of several orders each row gets its own line ("Cancelled · $24.84 refunded", or the alert icon and "Not cancelled: <reason>"), and the refund column goes away.
- **Kept, expired, changed, failed:** the body is drawn in `text-secondary` (still above 4.5:1) to show that the card is no longer active. No buttons.
- **Countdown:** "Expires in 0:42" with a clock icon under the buttons, only in the last minute. `role="timer"` with `aria-live="off"`, so a screen reader is not interrupted every second.
- **Sources:** inside the answer bubble, under a thin divider: 13 px `text-secondary` plain text, "From the rules: " and the section names joined with commas. Not a link, wraps to a second line. No line when there are no sources.
- **Accessibility:** the card is a `section` with an `aria-label` ("Address change, order FD554385773PW"); it is announced by the chat's polite live region, and focus is never moved into it (screen 5 shows the ring after the user tabs there). Result blocks have `role="status"`. Buttons are 48 px high and full width.

## Exact texts

Card, while it waits

| Where | Text |
|---|---|
| Address card title | Address change |
| Address rows | From / `<old address>` · To / `<new address>` |
| Table | columns Now / New; rows Flight time, Total (e.g. 9 min to 14 min, $24.84 to $29.35; 60 min or more as "1 h 12 min") |
| Waiting line (no free drone) | **All drones are busy. Takeoff in about 4 min.** / This time is an estimate. It is fixed only when you pay. (as in M5d) |
| Cancel card title | Cancel order · Cancel 3 orders |
| Order row | `<shop>` / `<tracking number>` / Refund / $24.84 |
| Sum row (2 orders or more) | Total refund / $71.30 |
| Under the cancel rows | Full refund to the card you paid with. |
| Hint above the buttons | Only a button confirms this. Writing “yes” in the chat does nothing. |
| Buttons, address | Change address / Keep as is |
| Buttons, cancel | Cancel order (or Cancel 3 orders) / Keep as is |
| Busy | Changing… · Cancelling… |
| Countdown (last minute only) | Expires in 0:42 |

Card, after the button (title in bold, second line muted)

| State | Text |
|---|---|
| Address changed | **Address changed** / New total $29.35. Pay on the order screen. |
| Order changed meanwhile | **Address not changed** / The order has changed. Check the new price. (the server's `ORDER_CHANGED`) |
| One order cancelled, demo card | **Order cancelled** / $24.84 refunded. |
| One order cancelled, mono | **Order cancelled** / Your refund is being processed. |
| One order refused | row: Not cancelled: The drone has already left · **Order not cancelled** / Nothing was refunded. |
| All of several cancelled | rows: Cancelled · $24.84 refunded · **3 orders cancelled** / $71.30 refunded. |
| Row of a mono order | Cancelled · refund is being processed |
| Partly done | refused row: Not cancelled: `<server reason>` · **2 of 3 orders cancelled** / HS412907318UA was not cancelled. |
| Kept (button, a newer request, or "Clear chat") | **Kept as is** / Nothing was changed. |
| Expired | **This request has expired** / Nothing was changed. Ask again if you still need it. |
| Failed (`running` for over 2 minutes) | **Something went wrong** / Check your orders. |

Reasons per order are the server's own refusal texts: "The drone has already left", "This order is not paid", "This order cannot be cancelled", "Could not cancel, try again".

Result message that the server adds after the button (no model request): "Done. FD554385773PW now goes to 26 Wall St, New York. The new total is $29.35." · "Done. FD554385773PW is cancelled and $24.84 is refunded." · "Done. FD554385773PW is cancelled. Your refund is being processed." · "Done. All three orders are cancelled and $71.30 is refunded." · "Two orders are cancelled. HS412907318UA was not: the drone has already left." · "OK, the address stays as it is." · "OK, your orders stay as they are."

Sources line: "From the rules: Cancelling and refunds" · "From the rules: Weather and delays, Cancelling and refunds". The section names are the headings of the rules text (Task 1); "Weather and delays" is only an example.

The assistant's bubbles in the mockup ("Press “Change address” on the card to confirm.", "I can’t confirm it for you. Press “Cancel order” on the card above.", "The rules do not mention this.") are examples of model text, not fixed strings.

## Components

Reuse: `AssistantPage` (bubbles, avatar, input, spinner), `Button` (primary; its inactive and loading looks), `Spinner`, the Now / New table and the waiting line as drawn in `PaymentSheet/AddressChange` (copy the look, do not import while M5d is open), shop icons as in `ParcelCard`, the alert drawing of `public/icons/alert.svg`.

Add: `ActionCard` (`src/components/ActionCard/`): title, order rows, address rows, table, footer (buttons, countdown, or result block). An outlined button look on a `surface` card (border `text-secondary`; the existing ghost border is too faint on `surface`). A check-in-circle, a dash-in-circle and a clock icon. The sources line in the assistant bubble.

## Open questions for the owner

1. The result is shown twice: in the card's footer and in the message the server adds (Task 6). Keep both, as drawn, or make the message shorter (only "Done.")?
2. The hint "Only a button confirms this. Writing “yes” in the chat does nothing." is on every waiting card. Is the wording right, or should it be shorter?
3. "Keep as is" is an outlined button as large as the action. The address preview in the payment sheet uses a text link ("Keep current address") instead. Is the button right here?
4. After "Address changed" the card only says "Pay on the order screen." Should it get an "Open order" button, like the M5 answers have? The same question for "The order has changed. Check the new price."
5. The address table shows only flight time and total, as the plan says. The payment sheet's preview also shows delivery and taxes. Add them?
6. A card replaced by a newer request looks the same as one answered with "Keep as is" (the server has one `declined` status). Is that enough?
7. "Full refund to the card you paid with." does not mention that a used promo is not given back (the server's rule today). Should the card say it?
8. A mono order is paid in UAH. The card shows the refund in $, like the rest of the app. Is that right?
