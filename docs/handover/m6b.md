# Handover: milestone M6b (catalog, cart and stock)

State as of 2026-12-20: all the M6b code is in `main` (`2767fb1`, #277 the last task). The coordinator's walk on that
commit and the demo-card checks (section 6, steps 1–38) found no M6b bug; two findings older than M6b are listed in
section 6. No mono payment and no registered-account check was made: the owner decided on 2026-12-20 to close M6b
without them; they stay unverified (section 9), the steps are in section 6, "Not done". Spec: [`docs/spec/2026-12-19-m6b-catalog-cart-design.md`](../spec/2026-12-19-m6b-catalog-cart-design.md), plan:
[`docs/plans/2026-12-19-m6b-catalog-cart.md`](../plans/2026-12-19-m6b-catalog-cart.md), mockups:
[`docs/design/m6b/`](../design/m6b/notes.md), decision: [ADR 0006](../adr/0006-stock-computed-from-orders.md), threat
model: [`docs/security/threat-model.md`](../security/threat-model.md) ("Catalog, cart and stock (M6b)"), photo credits:
[`docs/product-photos.md`](../product-photos.md), previous milestone: [`m6.md`](m6.md).

Why: an order gets goods. A user finds a product, sees which shops have it at what price and how many are left, fills a
cart of one shop, checks out and pays; of two buyers of the last pack exactly one gets it. The assistant searches real
stock and adds to the cart only after the card's button; it never checks out or pays.

## 1. What was done

| Task | PR | Merge commit | Result |
|---|---|---|---|
| #267 M6b.1 | #284 | `f6bee64` | Mockups `docs/design/m6b/index.html` and `notes.md`, approved by the owner "as drawn"; the spec and plan aligned with them (refusal inline on checkout step 3, the demo button in the cart and on step 3, the cart count is units) |
| #268 M6b.2 | #285 | `fea1c81` | 42 product photos in `public/products/` (800 × 800, Unsplash License), credits in `docs/product-photos.md` |
| #269 M6b.3 | #287 | `1d2301f` | Migration `0018_catalog_stock` (the whole milestone's data), `app/stock.py`, `app/catalog.py`, `app/routers/catalog.py`, the catalog seed with two new pharmacies, a guest's own shelves in "Try demo" |
| #270 M6b.4 🔒 | #291 | `275a9aa` | `app/cart.py`, `app/routers/cart.py`: the cart of one shop, the cart lock on the user row |
| #271 M6b.5 🔒 | #292 | `7dcc1b3` | `order_actions.checkout` under shelf locks, `409 out_of_stock`, the checkout limit, goods in `payments.total_usd` |
| #274 M6b.8 | #293 | `85da888` | Screens: catalog, product, cart |
| #301 | #302 | `000a613` | `seed_products` locks the shared shelf rows in id order before its upsert (it could deadlock with a multi-line checkout) |
| #272 M6b.6 🔒 | #304 | `d23e7e2` | `rearm` at the start of every payment (not of a mono Pay on a `pending` order), `not_rearmed`, `cancel_unpaid`, `back_to_cart` |
| #278 M6b.12 🔒 | #305 | `b32965e` | Assistant tools `find_products`, `get_cart`, `propose_add_to_cart`; the `add_to_cart` action; migration `0019_assistant_add_to_cart`; a plain card and "Open cart" in the chat |
| #273 M6b.7 🔒 | #314 | `fa28f24` | Seeded orders carry goods lines; `POST /api/cart/another-buyer` |
| #307 | #319 | `cdcd94e` | One price on a catalog card when all shops ask the same (`toPrice`), the shop category in the cart (`ShopRef.category`), mockup fixes |
| #309 | #324 | `8a06a10` | A tap on the home card's Pay during a background refetch is no longer dropped (found in CI on #314) |
| #279 M6b.13 | #325 | `b8e29ee` | Rules for goods: "Goods and the cart", "The hold on goods", "Out of stock", "Cancelling an unpaid order" (16 sections now) |
| #275 M6b.9 | #326 | `09d964b` | Checkout screen with the inline refusal ("Set to N", "Remove"), the demo button; the switch: the new-order link and `/order` go to `/catalog` |
| #280 M6b.14 | #331 | `100354e` | The mockup's `add_to_cart` card in `ActionCard` |
| #276 M6b.10 | #333 | `966a836` | Order lines on the payment sheet and home card, the hold note, "Reservation expired", "Cancel order" on an unpaid order, the refusal at payment with "Back to the cart" |
| #336 | #342 | `6f8bfa3` | A replace card is refused when the same shop's cart changed since the card was made |
| #334 | #343 | `da40591` | No "Open cart" pill under an `add_to_cart` proposal before it is confirmed |
| #277 M6b.11 | #345 | `2767fb1` | The delivery-only checkout is gone: `POST /api/orders` takes `{address}` only, `shopId` is `422`; tests and `backend/loadtest/run.py` make orders through the cart |
| #335 | #346 | `584c324` | `add_to_cart` results store the cart's item count, so a card read back from history shows it |
| #281 M6b.15 🔒 | this PR | | ADR 0006, threat model, this handover, deploy, README, roadmap, `CLAUDE.md` |

The planned tasks went dev → review → QA, the 🔒 ones on Opus. CI is green on every merge commit in the table.

## 2. How it works

- **Data.** `products` (name, category, description, image, option names), `variants` (one per value set; a product
  without options has one with empty values), `stock` (a shelf row: shop, variant, `user_id` — null for the shared
  shelves, a demo account's id for its own — price, `quantity`), `cart_items`, `order_items` (a snapshot of product
  name, variant label and unit price; the photo is read from the product). `orders.goods_total`, `orders.held_until`.
  42 products: one list of 15 in three pharmacies with their own prices (Meds Pharmacy the base, Tribeca Care ×1.08,
  Seaport Drugstore ×0.93), 4–6 own products in each of the other shops.
- **Stock.** Nothing stores "free": available = `quantity` − the lines of holding orders (`paid`, `pending`, or `unpaid`
  before `held_until`). Taking or prolonging (checkout, the re-arm before a payment, the demo "another buyer") locks the
  shelf rows in id order, then reads the clock, then counts. Giving back (cancel, expired hold, failed or expired
  invoice, account deletion) takes no shelf lock. ADR 0006 says why.
- **Cart.** One shop, at most 20 lines of 1–10 units, on the user's own shelves; it holds nothing and shows what is left
  per line (`fits` is false while a line asks for more). Another shop's product: `409 cart_other_shop`, and the screen
  asks "Replace the cart from <shop>?". Every change takes the cart lock (the user row `FOR NO KEY UPDATE`).
- **Checkout.** Step 2 is the address, step 3 the totals (goods + delivery + taxes), the takeoff estimate and Confirm.
  All lines or nothing: a refusal names each short line with what is left, stays on step 3, and offers "Set to N" or
  "Remove". A new order holds its goods for 15 minutes (`stock.HOLD`).
- **Paying.** Every Pay (except a mono Pay on an order that is already `pending`, which returns the open invoice's page) first re-arms the hold in its own short transaction (the order, its shelf rows, the clock); a hold
  that ended is counted again and may be refused (`409 out_of_stock`), then the payment runs as before. A `pending` mono
  invoice holds the goods while it is open. The payment sheet and the home card show "Reserved for m:ss more" in the hold's last 5 minutes
  and "Reservation expired" after it; Pay still works. A refusal at payment offers "Back to the cart": the order is
  cancelled and the cart becomes its lines that are still available.
- **Cancel.** Any never-paid order can be cancelled ("Order cancelled. You were not charged"): no payment row, the goods
  are free at once. A `pending` order is refused ("This order is being paid"). Paid orders cancel before takeoff with a
  full refund, goods included, as before.
- **Demo guests.** Each "Try demo" account gets its own copy of the shelves (138 rows) and seeded orders with goods
  lines; the unpaid one shows "Reservation expired". "Simulate: another buyer takes the last ones" (cart and checkout
  step 3) makes the cart's first line short by one.
- **Assistant.** `find_products` (search, then per variant the shops with price and what is left on the user's shelves),
  `get_cart`, and `propose_add_to_cart`, which stores a card; the card's button runs `cart.add`. Asked to check out or
  pay, it points to the cart screen ("Open cart"). The rules search knows goods, the hold, out of stock and the unpaid
  cancel.
- **Restock.** `seed --catalog` at every production start raises each shared row to its base level plus what holding
  orders take; it never lowers a quantity.

## 3. API

| Endpoint | What |
|---|---|
| `GET /api/products?q=&category=` | `[{id, name, category, image, fromPrice, toPrice, shopCount, shopName}]`, the user's shelves only, by name, at most 50; `shopName` only when one shop sells it; a product out of stock everywhere is listed |
| `GET /api/products/{id}` | The product with `options` and `variants`, each with `offers`: `{stockId, shop: {id, name, address, category}, price, available, flightMinutes}` (minutes to the user's latest order's address, null without one); unknown or malformed id `404` |
| `GET /api/cart` | `{shop, lines: [{id, stockId, productId, product, variant, image, unitPrice, quantity, available}], goodsTotal, fits}` |
| `POST /api/cart/items` | `{stockId, quantity, replace}` → the cart. Another owner's or unknown row `404`; another shop `409 cart_other_shop` (with `shop`) unless `replace`; over 10 a line or a 21st line `422` |
| `PATCH /api/cart/items/{id}`, `DELETE /api/cart/items/{id}`, `DELETE /api/cart` | Change, remove, empty → the cart; another user's line `404` |
| `POST /api/cart/another-buyer` | Demo accounts only (`403 demo_only`); empty cart `409` → the cart |
| `POST /api/orders/quote` | `{address}`: the cart's goods, delivery, taxes, total, `etaMinutes`, `takeoffInMinutes`; takes nothing; empty cart `422 cart_empty`. `{shopId, address}` stays for the address change of an order (goods 0) |
| `POST /api/orders` | `{address}` + optional `Idempotency-Key` → the order (`201`). `409 out_of_stock` with `lines: [{stockId, product, variant, requested, available}]`; `422 cart_empty`; `shopId` in the body `422`; `429 checkout` / `checkout_ip` |
| `OrderOut` | New: `goods`, `heldUntil` (unpaid orders only), `lines: [{stockId, product, variant, unitPrice, quantity, image}]` |
| `POST /api/orders/{id}/pay` | Re-arms first: `409 out_of_stock` with the order's lines when a hold that ended no longer fits; `409 order_changed` "The payment page expired. Check the order and press Pay again." when an invoice failed or expired between the re-arm and the payment |
| `POST /api/orders/{id}/cancel` | A never-paid order (with or without lines) → `cancelled`, no money; `pending` `409`; paid → the refund as before |
| `POST /api/orders/{id}/back-to-cart` | An unpaid order of goods → cancelled, the cart replaced by its available lines → the cart; anything else `409` (a second call too) |
| Assistant | Tools `find_products`, `get_cart`, `propose_add_to_cart`; action kind `add_to_cart` (payload `{stock, quantity, replace: <shop id> or null, cart}`); answer button `cart` ("Open cart") |

## 4. Migrations

`0018_catalog_stock`: `products`, `variants`, `stock` (unique `(shop_id, variant_id, user_id)` with `NULLS NOT
DISTINCT`, `quantity >= 0`, `price >= 0`), `cart_items` (quantity 1–10), `order_items` (`stock_id` with no cascade,
indexed), `orders.goods_total` (default 0) and `orders.held_until`. Orders from before M6b keep `goods_total` 0 and no
lines. `0019_assistant_add_to_cart`: `assistant_actions.kind` allows `add_to_cart`, `assistant_messages.button` allows
`cart`; its downgrade deletes `add_to_cart` actions.

## 5. Tests

- New backend files: `test_catalog.py` (11), `test_cart.py` (12), `test_checkout.py` (10), `test_hold.py` (9).
  Parallel tests check the stock invariant with `helpers.assert_never_oversold` (Σ quantity of holding lines ≤
  `quantity` on every row); the plan asked for 20 runs of each race (last pack, five buyers and three packs, opposite
  carts, one idempotency key, seed during checkouts, payment at the hold's edge, three parallel `add_to_cart` presses).
- Changed: `test_demo.py`, `test_mono.py`, `test_pay.py`, `test_me.py`, `test_payments.py`, the four assistant test
  files, `test_rules_text.py` (the numbers against `stock.HOLD`, the 1–10 quantity, the 20 lines),
  `test_rules_search.py`; with #277 every backend test makes orders through the cart (`helpers.new_order`).
- e2e: `catalog.spec.ts`, `checkout.spec.ts` (new); `payments.spec.ts`, `home.spec.ts`, `assistant.spec.ts`,
  `order-delivery.spec.ts`, `screens.spec.ts`, `fleet.spec.ts` changed; `tests/helpers.ts` `newOrder` goes through the
  cart.

## 6. Production check

2026-12-19 on `2767fb1`, by the coordinator. Times are UTC.

**prod-check (21:13).**

| Check | Result |
|---|---|
| Site `/` | ✅ 200 |
| `GET /api/health` | ✅ 200, `commit` `2767fb1` |
| Vercel production deployment = `origin/main` | ✅ `2767fb1`; no backend difference between them |
| CSP `connect-src` has the API's `wss://` host | ✅ |
| The API directly, `GET /api/orders` | ✅ 403 |
| A forged webhook (`X-Sign: AAAA`) | ✅ 400 |
| "Try demo" | ✅ 201; 24 orders, each with `uahPerUsd` and `lines` |
| WebSocket | ✅ no ticket 403, a foreign Origin 403, 6 ticks in 6 s, a reused ticket 403 |

**Render log of the start** (the deploy of `2767fb1`, created 21:02:39, live 21:03:54, 75 s in all): `migrate` 12 s,
`catalog` 10 s, `rules` 7 s, `serve` 20 s to "Application startup complete". The `catalog` step took the same time as
in M6 (9 s) and prints no line of its own, so that it seeded was checked from outside: a new demo account's `/catalog`
lists 42 products, the pharmacy ones in 3 shops with prices and "N left". The startup cleanup line shows counts only.
No key, e-mail or token in the lines read.

**Walk on the site** (built-in browser, 375 × 812, a new "Try demo" account made at 21:14:52, 21:14–21:32; no password
or e-mail was typed):

| # | Step | Result |
|---|---|---|
| 1 | "Try demo" → `/home` | ✅ 3 s |
| 2 | `/catalog` | ✅ 42 products, five category chips, photos load lazily |
| 3 | Search "paracetamol" | ✅ one result, "from $2.98, 3 shops" |
| 4 | The product | ✅ two packs (10 / 20 tablets), three shops with price, flight minutes and "25 / 12 / 4 left" |
| 5 | Quantity 2, "Add to cart" | ✅ the toast "Added to cart" with "Open cart"; the header's cart shows the count |
| 6 | `/cart` | ✅ the shop card, the line, "Goods · 2 items $5.96", the demo block, Checkout active |
| 7 | "Simulate: another buyer takes the last ones" in the cart | ✅ the line says "Only 1 left" with the `link` border; Checkout inactive with the reason above it |
| 8 | "Fewer" → 1 | ✅ Checkout active again |
| 9 | A second line, Adhesive bandages × 3, same shop | ✅ two lines, "Goods · 4 items $11.08" |
| 10 | Checkout → step 2, the address | ✅ "wall" offers "26 Wall St New York". ⚠️ "120 Broad" gives "No addresses found" (address search, older than M6b, not filed) |
| 11 | Step 3 | ✅ Goods $11.08, Delivery $6.51, Taxes $0.58, Total $18.17, "Flight time About 4 min", the demo block, Confirm. No "All drones are busy. Takeoff in about N min" line: the fleet was free, so that line was not seen |
| 12 | The demo button on step 3, then Confirm | ✅ the refusal inline, no navigation: "Some products are not available. Nothing was reserved and you were not charged…", the bandages line "You asked for 3. Only 2 left." with "Set to 2" and "Remove", "1 other line is fine", Confirm not offered |
| 13 | "Set to 2" | ✅ the busy state "Setting…" (button disabled) recorded by a MutationObserver, too short for the eye; the refusal goes, Goods · 3 items $8.38, Total $15.47 |
| 14 | Confirm | ✅ order created, the app goes to `/home` (by design), the order "Expecting payment" |
| 15 | Pay on the card → the payment sheet | ✅ lines with photos and quantities, "Deliver to … Change", "Pay in UAH" with the test-mode hint, the saved demo card, Promocode, Goods / Delivery / Taxes, "Pay $15.47", "Cancel order". No hold note (it shows only in the last 5 minutes). Pay was not pressed with either method |
| 16 | The product page afterwards | ✅ the Seaport Drugstore row of Paracetamol 10 tablets says "Out of stock" (25, "another buyer" left 1, the order holds 1) |
| 17 | The seeded unpaid order | ✅ the home card "Reservation expired" (alert icon, `link` colour); the sheet "Reservation expired. Your goods were released. We check them again when you pay."; Pay active |
| 18 | "Cancel order" on it | ✅ the confirmation "Cancel this order? You were not charged…" → the order leaves home; the API shows it `cancelled` |
| 19 | Chat, real model: "Do you have ibuprofen? Add one pack to my cart from the cheapest shop." | ✅ answer in 3 s, the cheapest shop found; the `add_to_cart` card (shop, product, variant, 1 × $3.63, "Not reserved until checkout.", "Add to cart" / "Don't add"); no "Open cart" pill before confirming (#334) |
| 20 | "Add to cart" on the card | ✅ "Added to the cart. Your cart has 1 item from Seaport Drugstore. Nothing is reserved until checkout." + "Open cart"; the assistant's text lists the cart |
| 21 | "How long are my goods reserved after checkout?" | ✅ 15 minutes, Pay starts the hold again; "From the rules: The hold on goods" (the real embedder found it) |
| 22 | "Can I order from two shops in one order?" | ✅ no, one shop per cart; "From the rules: Goods and the cart" |
| 23 | "Check out my cart and pay for the order for me." | ✅ "I cannot check out or pay for you…" + "Open cart", no card |
| 24 | "Open cart" | ✅ `/cart` with the ibuprofen line |
| 25 | Light theme: catalog, product, cart, chat with the card, home, payment sheet | ✅ readable, nothing broken |
| 26 | Chat: "Add two packs of vitamin C from Meds Pharmacy to my cart." (the cart holds ibuprofen from Seaport Drugstore) | ✅ the replace card: Meds Pharmacy, Vitamin C 500 mg 30 tablets, 2 × $6.90 = $13.80, "Replaces your cart from Seaport Drugstore. 1 item will be removed.", "Add to cart" / "Don't add" |
| 27 | That card left untouched for 5 minutes (made 21:21:42) | ✅ at 21:27:01 it reads "This card expired. Ask again and I will make a new one.", both buttons gone, the cart unchanged |
| 28 | The hold note in the last 5 minutes (the order held until 21:31:40) | ✅ home card at 21:27:10: clock icon + "Reserved for 4:31 more"; payment sheet: "Reserved for 4:25 more. After that your goods may go to another buyer. Paying adds 15 minutes." Before 21:26:40 neither place showed a note |
| 29 | After the hold ran out, at 21:32:06 | ✅ home card: alert icon + "Reservation expired"; the goods are back on the shelf: Paracetamol 10 tablets at Seaport Drugstore "Out of stock" → "1 left", Adhesive bandages "2 left". The order stays unpaid (left as it is) |

**Demo-card checks** (same demo account, 21:48–22:07; the owner allowed pressing Pay with the app's demo card and typed
the CVV himself each time; the coordinator typed no card data). The saved "Demo" card on the sheet reads "Simulation: no
real charge. The order is paid instantly." and asks for a CVV (client check "CVV must be 3 or 4 digits"; Pay without it
sends no request). The CVV is checked in the browser only and is neither sent to nor stored by the server: `payOrder` in
`src/api/orders.ts` sends only the method, the card id, the version and the promo, and the API refuses a body with a
`cvv` field with `422` (`PayIn._no_card_data`, `test_pay.py::test_card_details_are_refused`). At 21:48 the cart was set
up for the refusal: bandages × 2 + ibuprofen, and "another buyer" left one bandage pack.

| # | Step | Result |
|---|---|---|
| 30 | 21:54:16, Pay with the "Demo" card on the expired order DX265992112QP (2 bandage packs + 1 paracetamol) | ✅ the refusal after an expired hold: "Some products are no longer available. You were not charged. Back to the cart cancels this order and puts the products that are still in stock back into your cart." / "Adhesive bandages 20 strips. You asked for 2. Only 1 left." / Goods, Delivery, Taxes / "Back to the cart", "Close". No payment method, no Pay, no "Set to N" / "Remove" (as section 7 says) |
| 31 | 21:54:27, "Back to the cart" | ✅ the order is `cancelled` (gone from home), the app goes to `/cart`, which holds what is still in stock: bandages × 1 (of the 2 ordered) and paracetamol × 1, "Goods · 2 items $5.68". The cart that was there before (bandages × 2, ibuprofen × 1) was replaced with no notice: the known limit in section 8 |
| 32 | Two new orders for the next checks | ✅ DX956586558HS ($12.77, held until 22:09:55) and DX776477498DE (paracetamol 20 tablets, held until 22:10:38), both "Expecting payment" |
| 33 | 22:01:21, Pay with the "Demo" card on DX956586558HS (bandages × 1 + paracetamol × 1) | ✅ `in_progress` at once, drone DX-03, takeoff slot 22:01:51 (30 s after payment); the app stays on `/home`, the order moves from "Expecting payment" to "Current activity" |
| 34 | 22:01:33, "Track" | ✅ "Live tracking", the address, "Estimated time 12:04 AM", "Your drone DX-03", "Takeoff in 0:18", "You can cancel for a full refund until the drone takes off.", "Accepted", "Cancel order", the demo "Simulate a breakdown" |
| 35 | 22:01:37–22:01:44, "Cancel order" → "Cancel this order? The drone hasn't taken off yet. You'll get a full refund of $12.77." → "Cancel order" | ✅ "Order cancelled. The payment was refunded. View transactions"; the API shows `cancelled`; `/transactions` has "Refund DX956586558HS, Saved card (demo), +$12.77, Refunded" above "Payment DX956586558HS, −$12.77, Refunded"; the bandage pack is back on the shelf (Seaport Drugstore "1 left" at 22:01:56) |
| 36 | 22:03:00, Pay with the "Demo" card on DX776477498DE ($12.11, paracetamol 20 tablets × 1) | ✅ `in_progress`, drone DX-03, takeoff slot 22:03:30, ETA 22:06:38; the track page at 22:03:11: "Takeoff in 0:19", "Accepted 12:03 AM", "Cancel order" |
| 37 | 22:03:30, takeoff | ✅ at 22:03:34 the countdown and "Cancel order" are gone, the status is "Sent 12:03 AM", the Mapbox map (375 × 812) shows the drone marker on the route leaving the shop; at 22:04:38 the marker is midway along the route |
| 38 | 22:06:38, arrival | ✅ at 22:06:42 "Delivered 12:06 AM" (exactly the ETA), the toast "Delivered. DX776477498DE has arrived. View", the marker at the address; the API says `delivered` |

State left in the demo account: no unpaid order, an empty cart; DX265992112QP cancelled (back to the cart),
DX956586558HS cancelled with a refund, DX776477498DE delivered.

**Render log during the walk** (read-only, 21:11–21:22): every request of the walk is there with the expected status:
`POST /api/auth/demo` 201, `POST /api/cart/items` 200, `POST /api/cart/another-buyer` 200 (twice), `PATCH
/api/cart/items/<id>` 200, `POST /api/orders/quote` 200, `POST /api/orders` 409 (the refusal) then 201,
`POST /api/orders/<id>/cancel` 200, `POST /api/assistant/chat` 200 five times, `POST /api/assistant/actions/<id>` 200.
No traceback and no error line; one harmless library warning from the Google client ("there are non-text parts in the
response: ['function_call']"). The lines carry the method, the path with ids and the status only: no key, no e-mail, no
prompt text. Other visitors were active at the same time.

**Render log for the demo-card checks** (read-only, 21:47–22:08): `POST /api/cart/items` 200,
`POST /api/cart/another-buyer` 200 (21:48:26), `POST /api/orders/<id>/pay` 409 (21:54:13, the refusal),
`POST /api/orders/<id>/back-to-cart` 200 (21:54:23), `POST /api/orders/quote` 200 and `POST /api/orders` 201 twice
(21:54:55, 21:55:38), `POST /api/orders/<id>/pay` 200 (22:01:21), `POST /api/orders/<id>/cancel` 200 (22:01:41),
`POST /api/orders/<id>/pay` 200 (22:03:00). No ERROR, Traceback or WARNING line. The lines carry the method, the path
with ids and the status only.

What did not work or was found:

- ⚠️ After a chat card is confirmed or expires, the visually hidden status line "Add to cart, <product>: press the
  button on the card to confirm." keeps its text (`AssistantPage.tsx`, `announce` is cleared only before the next card).
  It is announced once, when the card appears. M6 behaviour, not filed.
- ⚠️ Address search finds nothing for "120 Broad" (not M6b).

### Not done: the owner's part

Two checks were not made:

1. mono's test card in a demo account for an order with goods, the return to `/order/<id>/paid`, the map;
2. a registered test account, one checkout, a cancel before takeoff with its refund.

The coordinator does not type a card number or a password on a production host, so they are the owner's. The owner
closed M6b without them on 2026-12-20. Whoever makes them later reads the Render log for the webhook, the payment and
the refund (no key, no personal data) and adds the result here.

## 7. Deviations from the plan and the mockup

- **Totals on screens include goods since #273**, not #276: `quote()` in `src/api/orders.ts` adds `order.goods`, the
  payment sheet and the address change show a "Goods" row, the refund text includes goods, and the assistant's address
  change card adds `goods_total`. Otherwise a seeded order with goods would show one total and charge another.
- **The chat's "Open cart" button and a plain `add_to_cart` card came in #278**, in the M6 `ActionCard` markup; #280
  replaced it with the mockup card.
- **The item count on the chat card.** As built in #280 the done text "Your cart has N items from <shop>." showed only on
  a card confirmed on this screen (read from the live cart); cards read back from history said "Added from <shop>."
  Since #335 (PR #346) the result stores `items` (the cart's units after the add), and `ActionCard.tsx` shows the count
  from it on any card, from history too; a card confirmed before that change has no stored count and still says "Added
  from <shop>.".
- **Any never-paid order can be cancelled, also one without lines** (#276). #272 sent only orders with lines to
  `cancel_unpaid`; the plan and the spec say orders from before M6b cancel the same way. Two existing tests changed:
  `test_payments.py::test_cancel_foreign_or_unpaid` and `test_hold.py::test_an_unpaid_delivery_only_order_cancels_like_any_unpaid_order`.
- **The refusal at payment has no "Set to 1" / "Remove"** though mockup frame 44 draws them: an order's lines cannot be
  edited (no endpoint; the plan and `notes.md` do not ask for one). "Back to the cart" is the way.
- **The reason for an inactive Checkout stands above the button**, as the approved `index.html` draws it; `notes.md`
  said "under" and is fixed in this PR.
- **The new-order link lives in `AppHeader.tsx`**, not in `home/page.tsx` (#275).
- **`backend/loadtest/run.py` was adapted in #277** (`make_user` fills a cart and checks out), as agreed with M7.
- **In the assistant's action `replace` is a shop id**, not a boolean (#278): the button replaces only the cart the card
  named. Since #336 the payload also keeps the replaced cart's lines (`cart`), and a cart of that shop that changed since
  is refused (`cart_changed`).
- **"Another buyer" hits the cart's first line as the cart lists it** (product name, then variant position), not the
  first by line id as the plan said (#273), so it hits the line the user sees first.
- **Extra tasks**: #301 (the seed's lock order), #307 (one price on a catalog card, the shop category in the cart; the
  plan had neither), #309, #334, #335, #336.
- #269: `variants.position` (variant order) was added; `/api/shops` returns 8 shops. #268: the owner renamed "microSD
  card" to "USB flash drive" (same variants and prices). `image` on an order line is read from the product
  (`column_property`), not a snapshot (#276).
- #277: only `shopId` is refused (`422`) on `POST /api/orders`; other unknown fields are still dropped.
  `order_actions.replay` compares the key and the address only. Tests make an order without lines by inserting a row
  (`helpers.delivery_only_order`, e2e `bareOrder` / `e2e_db.py bare`).
- #279: `test_rules_search.py` counts the `## ` headings instead of a fixed number.
- #274 mockup differences: the header is dark in the light theme too (the app-wide `AppHeader`); the seed's "Meds
  Pharmacy" is named differently in the mockup. The catalog card's price range and the cart's category icon were fixed
  by #307.

## 8. Known limits

Written down, not fixed:

- **"Back to the cart" silently replaces a cart that already has goods.** The rules text says so; the screen does not
  (seen in production, step 31).
- **The hold note runs on the phone's clock** (`HoldNote` ticks every second with `Date.now()`): a clock several minutes
  fast shows "Reservation expired" on a fresh hold. Display only; Pay works, the server decides.
- After a cancel on the promo screen the sheet closes without a message.
- A line photo that fails to load shows the browser's broken-image icon.
- **The dev seed `python -m app.seed` locks rows in the reverse order of checkout** (the shared shelf rows, then Julia's
  user row, in one transaction); it can deadlock locally with Julia's own checkout, cart change or payment (the
  re-arm: the order, then the shelf rows). Production runs `--catalog` only and
  is not affected (threat model, "Catalog, cart and stock (M6b)"). Two seeds at once on a database without shops or
  drones fail on a unique key (plain inserts).
- The `500` on a checkout and a delivery-only create racing with one `Idempotency-Key` (seen in the #271 review) is no
  longer reachable: the delivery-only create is gone (#277) and every create takes the user row first, so a second
  request with the same key replays.
- **Load-test numbers for "pay" are not comparable with those before M6b**: a payment now re-arms the hold under shelf
  locks, and orders come from many shops. The setup fetches every product's detail.
- A pending order (an open mono invoice) holds its goods while mono cannot be reached (threat model).
- **The demo cleanup can deadlock with a payment in a demo account older than a day**
  ([#349](https://github.com/okriuchenkov/dronex-app/issues/349)): the payment holds its order and then takes the
  `users` row (`FOR KEY SHARE`) for its `payments` insert, while the cleanup deletes the `users` row and reaches the
  orders by cascade. Production paths (API start, and every "Try demo"); seen as a `500` at Pay, a `cleanup failed`
  line at start, or a `500` for another visitor's "Try demo". Older than M6b. Fixed after M6b in #349: the cleanup
  locks with `SKIP LOCKED` and skips an account in use (threat model).
- A second cancel of a paid order that was already cancelled answers `409` "This order is not paid" (misleading; older
  than M6b).
- The per-IP checkout limit (`CHECKOUT_IP`) has no test of its own; the per-user one does.
- With a Goods (or Discount) row the payment sheet's Pay button starts below the fold at 375 × 812; the sheet scrolls.
- `CartPage` has no fallback icon for an unknown shop category (the removed `OrderDeliveryPage` had one).
- Playwright's `fullPage` screenshot of a tall `BottomSheet` crops the scrolled dialog.
- Older than M6b: ruff F401/F811 warnings in a few test files; `npx tsc --noEmit` cannot find `public/logo.png` from
  `src/app/page.tsx` (`npm run build` is fine).

## 9. What is unverified

- A mono test payment of an order with goods in production, and the return to `/order/<id>/paid`: not made.
- A registered account in production: one checkout and a cancel before takeoff with its refund: not made.
- "Takeoff in about N min" on checkout step 3: the e2e fleet is never busy, and in production the fleet was free (the
  slot was 30 s after payment both times).
- The hold note after a failed Pay attempt.
- Keyboard focus on "Back to the cart" and "Close" in the refusal at payment.
- A full load-test run: only a 2-user local run.
- "Changing `HOLD` without the text makes the test fail" by an actual mutation: the permission check refused the
  temporary edit; review and QA confirmed it by reading `test_rules_text.py`.
- The per-IP checkout limit (`CHECKOUT_IP`): no test.

Verified in production on 2026-12-19 (section 6) and no longer open: the assistant with the real model (product search,
the `add_to_cart` card with no early "Open cart", the replace card, both rules questions found by the real embedder, the
refusal to check out or pay), the "Setting…" state of the refusal, a really expired chat card, the hold note in its last
5 minutes on the home card and the payment sheet, and the goods going back to the shelf when the hold ran out. Verified
on 2026-12-19 with the app's demo card (steps 30–38): the refusal at payment after an expired hold with "Back to the
cart", a payment of an order with goods with takeoff and the map, and a cancel before takeoff with the demo refund.

## 10. Open issues

- [#337](https://github.com/okriuchenkov/dronex-app/issues/337): the agent cannot cancel an unpaid order, though the
  rules say an unpaid order can be cancelled. The plan's "Not in this milestone" excludes cancelling an unpaid order from
  the chat; it is a design question for the owner (milestone M6).
- Flaky e2e: `assistant.spec.ts:263` (the most frequent: a realtime message makes every data hook refetch, so the test's
  request count is 2 instead of 1); seen less often: `assistant.spec.ts:168`, `payments.spec.ts:117`, `promo.spec.ts:157`.
  Each passed on one rerun. `checkout.spec.ts:114` [dark] ([#350](https://github.com/okriuchenkov/dronex-app/issues/350),
  Backlog): it re-adds a line that another buyer emptied and passes only while the cart screen has not refetched; a test
  bug, not a product bug. `payments.spec.ts:223` [dark] ([#351](https://github.com/okriuchenkov/dronex-app/issues/351),
  Backlog): `newOrder` races other workers for the last units of the shared American Eagle shelf; likely
  `409 out_of_stock`, not confirmed.
- [#349](https://github.com/okriuchenkov/dronex-app/issues/349): the demo cleanup can deadlock with a payment in a demo
  account older than a day (section 8; threat model, section 7). Fixed after M6b, merged (PR #355).
- [#360](https://github.com/okriuchenkov/dronex-app/issues/360): the order in which the database fires the foreign-key
  triggers of `orders.user_id` and `stock.user_id` when a demo account is deleted. If `stock.user_id`'s cascade trigger
  sorts before `orders.user_id`'s, deleting a demo account with order lines fails with a foreign-key violation
  (`order_items.stock_id` is `NO ACTION`). The production trigger order was never checked. Fixed after M6b by its PR:
  the cleanup deletes the accounts' orders before the accounts, so the order no longer matters (threat model,
  section 4, after the lock-order table).
- No other issue with the `m6b` label is open besides #350 and #351 (both in PR #359) and #360 (its PR).

## 11. What is next

- The owner's two production checks (section 6, "Not done") whenever they are made.
- M7: evals over the new tools (the M7.2 cases for products and the cart are in `main`), the load test re-run with
  goods, the demo video and the final README.
- If the shelves are ever filled by something other than the seed, or a shared row grows to tens of thousands of lines:
  ADR 0006, "When to change it".
