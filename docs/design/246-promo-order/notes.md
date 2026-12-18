# #246: a promo goes to the order the user chose (mockups)

Open `index.html`: 18 screens, each in dark and light at 375 px. Tokens only from `docs/design/README.md`; icons and logos from `public/`.
The promo list, the cards, the payment sheet and the bottom sheet are the existing ones. Sections: A (from a payment sheet), B (from the tab bar), C (loading, many orders, long names, focus).

## Decisions

- **The order travels in the address.** The sheet's "Promocode" link opens `/promo?order=<id>`. An id that is not one of the user's unpaid orders is ignored and the screen behaves as from the tab bar (no message).
- **Order line (A2).** Above the list: a muted label "Promo for order" and the line "**FD554385773PW** · American Eagle". Plain text on the page, no new card, so the screen stays the 50-promo mockup plus two lines.
- **Back instead of the bell (A2, A5).** With an order, the header shows Back (`AppHeader` already has `back`). Back opens the same order's payment sheet without a promo, over the promo screen. So the user always gets back to the order they came from, with or without a promo.
- **Other shops' promos (A2, A3).** The order's shop promos come first with the usual link mark. The rest go under a muted heading "Not for this order": no link mark, shop and title in the secondary colour (contrast stays above 4.5:1; no opacity). They stay focusable (`aria-disabled="true"`, not `disabled`) so a tap or Enter can explain why: the existing status line (`role="status"`) under the list. No sheet opens.
- **The order's shop has no promo (A6).** One line in place of the usable list: "No promos for Colson Patisserie right now."
- **Tapping a usable promo (A4).** The payment sheet of the order from the address opens over the promo screen (as today), with the promo and the "Discount" row.
- **From the tab bar (B1, B2, B5).** List unchanged. One unpaid order of the promo's shop: its sheet opens at once. None: today's status line.
- **Order choice (B3, C2, C4).** Two or more unpaid orders of the promo's shop: the existing `BottomSheet` with the title "Choose an order", the promo under it, and one row per order: tracking number, shop, order total (before the discount), chevron. Rows look like the payment-method rows of the payment sheet (border, `surface`, radius 10, 64 px high). One tap on a row opens that order's payment sheet; there is no extra "Continue" button. Newest order first. The list scrolls inside the sheet (90% of the screen at most). Closing the sheet (Esc, backdrop) returns to the list with nothing applied.
- **Order line in the payment sheet (A1, A4, B2, B4).** Under the title "Payment": "**FD554385773PW** · American Eagle", 14 px, centred. Today the sheet shows only the address, so on the promo screen the user cannot check which order they are about to pay. This is the one change to the payment sheet itself; see open question 1.
- **Used promo (A7, B6).** A "Used" tag (the existing tag style of the payment sheet) replaces the link mark and the title turns secondary. A tap still shows today's "Promo already used". The API already returns `used`.
- **Loading (C1).** As today: the spinner until the promos arrive; while the orders load the cards do not react.
- **Focus (A3, C2).** The existing ring: 2 px `link` colour, offset 3 px on promo cards and 2 px on order rows.
- **Long names (C3, C4, C5).** The order line and the status line wrap; the shop name in an order row clamps to two lines; the total never wraps. The Amazon logo on the long-name card is a placeholder.

## Exact texts

| Where | Text |
|---|---|
| Promo screen, order line | Promo for order / **FD554385773PW** · American Eagle |
| Promo screen, heading of the other shops | Not for this order |
| Status line, another shop's promo (`role="status"`) | This promo is for DXL orders. Order FD554385773PW is from American Eagle. |
| Promo screen, the order's shop has no promo | No promos for Colson Patisserie right now. |
| Status line, no unpaid order (unchanged) | No DXL orders awaiting payment |
| Status line, used promo (unchanged) | Promo already used |
| Card tag, used promo | Used |
| Order choice, title / line under it | Choose an order / American Eagle -20% on delivery |
| Order choice, row | **FD554385773PW** / American Eagle / $24.84 |
| Order row, accessible name | FD554385773PW, American Eagle, $24.84 |
| Payment sheet, line under "Payment" | **FD554385773PW** · American Eagle |
| Header Back, accessible name (unchanged) | Back |

## Components

Reuse: `AppHeader` (`back` as a handler), `PromoPage` list and card, `BottomSheet`, `PaymentSheet`, `TabBar`, `Spinner`, `Icon` (`/icons/link.svg`, `/icons/chevron-right.svg`).
Add, all inside `PromoPage` and its CSS module: the order line, the "Not for this order" group with the muted card variant, the "Used" tag, the order-choice list inside a `BottomSheet`.
Change in `PaymentSheet`: the `/promo?order=<id>` link; the order line under the title; 8 px vertical padding on the promo row, so a three-line promo name does not touch the border (C5).

## Not in this mockup

- An empty promo list and a failed load of the promo screen look as today; the issue does not touch them.
- No light mockup of 50-promo exists in Figma; the light frames follow the tokens and the current app.

## Open questions for the owner

1. The order line under "Payment" is drawn in every payment sheet, also when it is opened from Home. Keep it everywhere, show it only on the promo screen, or drop it?
2. Order-choice rows show the tracking number, the shop and the total, as the issue asks. Two orders of one shop can still look alike; add the delivery address as a third line?
3. The "Used" tag is new: today a used promo looks like any other until it is tapped. Keep the tag?
