# M6b mockups: catalog, cart, checkout, payment sheet, assistant card (#267)

`index.html` is one self-contained file (inline CSS, the Kallisto font and the category icons embedded, no network).
59 states, each in dark and light, in a 375 px frame. Tokens only (`docs/design/README.md`). Numbers in captions match the
numbers in this file. Product photos are not in the repository yet, so every photo is a neutral box (`surface-2`, a border
and the category icon on a white disc) of the final size.

## Image sizes the screens use

One photo per product, square, 800 × 800 source (task #268). `next/image` makes the smaller ones.

| Where | Shown at (CSS px) | Notes |
|---|---|---|
| Catalog card | about 167 × 167 (card is half the width, 8 px padding), radius 14 | `sizes="167px"` |
| Product screen | 351 × 351 (full width minus 12 px margins), radius 20 | the only large one |
| Cart line | 64 × 64, radius 10 | |
| Refusal line, chat card, payment sheet line | 48 × 48 / 48 × 48 / 44 × 44, radius 10 | |

## Decisions

- Catalog replaces step 1 of `/order`. The five category chips are a scrolling row (3 and a half visible); no "All" chip:
  no chip selected means all products. The cart entry sits in the header like the bell, with a unit count (4 = sum of quantities); no badge when empty.
- Product: the shop rows are radio rows. A shop with 0 left is shown but cannot be chosen. A variant that is out of stock
  everywhere is struck through in its chip but can still be chosen to see the rows; then "Add to cart" becomes the inactive "Out of stock".
  The quantity cannot go above what is left in the chosen shop.
- Adding does not leave the product screen: a status toast "Added to cart" with "Open cart".
- Cart: the line total is shown under the stepper; remove is a trash button. A line that does not fit gets a `link` border and the reason.
  Checkout is inactive until the cart fits, with the reason under the button.
- Refusal at checkout is shown inline on step 3 (the address and the cart are kept; no navigation). Each failed line has
  "Set to N" and "Remove". The spec said "the cart screen marks those lines"; the same list could be shown on the cart screen too. Open question 1.
- The demo button is drawn twice: in the cart (as the plan says; the line gets "Only N left" and Checkout turns inactive) and on step 3 (the way to the
  refusal, because the cart refreshes at once). It always hits the **first line** of the cart and leaves one fewer than the line asks for (0 if it asks for 1).
- Payment sheet: lines, then Goods / Delivery / Taxes, Pay, "Cancel order" as a quiet link. The hold note appears only in the last 5 minutes. It is a `notice` block with the clock icon.
  The expired note is a `notice` with the alert icon, in `link` color. Pay stays active when it is expired (the server counts again).
- "Back to the cart" replaces Pay in the refusal at payment; "Close" is a quiet link under it.
- Home card of an unpaid order: a line with the clock under the number; red-ish `link` color and the alert icon when expired.
- Chat card: the `ActionCard` of M6 with a product row (photo, shop, product, variant, quantity × price, line total). The
  "Replaces your cart from <shop>" part is a notice inside the card. "Open cart" is an outline pill under the answer.
- Focus is a white ring with an accent halo (as before). All tap targets are at least 44 × 44, every stepper button is 44 × 44.

## Texts, exactly

Catalog
- Title "Catalog". Search placeholder "Search products". Chips: "Pharmacy", "Clothes", "Bakery", "Pet store", "Electronics".
- Card: name (2 lines, then "…"), "from $3.20" for many variants or shops, "$49" when one price, then "3 shops" or the shop's name.
- Empty: "Nothing found" / "No product matches “unicorn”. Check the spelling or pick a category."
- Error: "Couldn’t load the catalog." + "Try again".

Product
- Title "Product". Option labels: "Size", "Color", "Pack" (food: "Box" in the build). Section "Where to buy".
- Shop row: name, address, "6 min flight" (only when the user has an earlier order), price, "4 left" / "2 left" (`link` color at 2 or less) / "Out of stock".
- Buttons: "Add to cart"; inactive "Out of stock"; busy "Adding…"; toast "Added to cart" + "Open cart".
- Error: "Couldn’t add to the cart. Try again." Load error: "Couldn’t load the product."
- Dialog: "Replace the cart from American Eagle?" / "A cart holds products of one shop. Adding this product removes the 3 items from American Eagle." / "Replace cart" / "Keep my cart".

Cart
- Title "Cart". Line: name, variant ("20 tablets", "M · Navy"), "$5.40 each", line total. Warnings "Only 2 left", "Out of stock".
- Total row "Goods · 4 items" (singular "1 item"). Button "Checkout".
- Reason under the inactive button: "Checkout is available when every line is in stock. Change the quantity or remove the line."
- Empty: "Your cart is empty" / "Find a product in the catalog and add it here." + "Open the catalog".
- Error: "Couldn’t load your cart."
- Demo: tag "Demo", "Demo accounts only. Takes the last packs of the first line (“Paracetamol 500 mg · 20 tablets”), so checkout is refused.",
  action "Simulate: another buyer takes the last ones", after pressing "Done. Another buyer took the last packs of “Paracetamol 500 mg · 20 tablets”."
  (on step 3: "…Takes the last packs of the first line, so Confirm is refused.")

Checkout
- Step 2 "Step 2 of 3 · Delivery address"; step 3 "Step 3 of 3 · Check the price and flight time"; title "Delivery"; links "Edit cart", "Change".
- Totals: "Goods · 4 items", "Delivery", "Taxes", "Total"; "Flight time" "About 6 min"; "All drones are busy. Takeoff in about 4 min." / "This time is an estimate. It is fixed only when you pay."
- Buttons "Confirm", busy "Confirming…", loading price "Calculating price…", error "Couldn’t calculate the price."
- Refusal: "Some products are not available" / "Nothing was reserved and you were not charged. The rest of your cart is unchanged."
  Line: "You asked for 3. Only 2 left." or "You asked for 1. Out of stock."; buttons "Set to 2", "Remove" (only "Remove" at 0); busy "Setting…";
  "1 other line is fine: Vitamin D3 1000 IU · 60 softgels."; under the inactive Confirm "Fix the lines above to continue."

Order and payment
- Sheet "Payment"; rows "Goods:", "Delivery:", "Taxes:"; "Pay $50.04", busy "Paying…"; link "Cancel order".
- Last 5 minutes: "Reserved for 4:32 more" / "After that your goods may go to another buyer. Paying adds 15 minutes."
- Expired: "Reservation expired" / "Your goods were released. We check them again when you pay."
- Cancel dialog: "Cancel this order?" / "You were not charged. Your goods are released at once and the order disappears from your list." / "Cancel order" / "Keep the order";
  error "This order is being paid. Try again in a minute."
- Done toast: "Order cancelled. You were not charged".
- Refusal at payment: "Some products are no longer available" / "You were not charged. Back to the cart cancels this order and puts the products that are still in stock back into your cart." + the failed line, "Back to the cart", "Close".
- Home card note: "Reserved for 4:32 more" / "Reservation expired".

Chat
- Card title "Add to cart"; hint "Not reserved until checkout."; buttons "Add to cart", "Don’t add"; busy "Adding…".
- Replace notice: "Replaces your cart from American Eagle" / "3 items will be removed."
- Done: "Added to the cart" / "Your cart has 2 items from Meds Pharmacy and Wellness Center. Nothing is reserved until checkout." + "Open cart".
- Declined: "Not added" / "You chose not to add it. Your cart is unchanged."
- Expired: "This card expired" / "Ask again and I will make a new one."
- Refused: "Couldn’t add it" / "Only 1 pack is left at this shop now. Ask me to search again."
- Under an answer: "Open cart".

## Components

Reuse: `AppHeader` (back + title variant of M2), `Button`, `TextField`, `AddressField`, `BottomSheet`, `PaymentSheet` (add the lines and the goods row), `ConfirmDialog`,
`EmptyState`, `LoadError`, `Spinner`, `ParcelCard` (hold note), `ActionCard` (new kind), `WaitingLine`, the demo block of M5d.
Add: `ProductCard`, `ProductImage` (`next/image` + the placeholder), `CategoryChips`, `OptionChips`, `ShopRow`, `QuantityStepper`, `CartButton` (header pill with a count), `CartLine`, `RefusalList`, `HoldNote`.

## Open questions for the owner

1. Where does the refusal show: inline on step 3 (drawn) or on the cart screen after a redirect? Inline keeps the address and shows the cart as it was.
2. The demo button in two places (cart and step 3): is the second one acceptable? Without it the cart screen disables Checkout before Confirm can be refused.
3. Cart count in the header is units (4) or lines (3)? Drawn: units.
4. The five category chips scroll sideways. Should they wrap on two lines to show all five at once?
5. The order's lines are shown on the payment sheet only. Should the tracking sheet and history detail show them too (not in the plan)?
6. "Reserved for 4:32 more" counts down in the last 5 minutes only; should the full hold time (for example "until 2:41 PM") show from the start?
