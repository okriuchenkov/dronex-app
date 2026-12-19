# M6b "Catalog, cart and stock": a user picks products, and two buyers cannot take the last pack

Status: approved by the owner 2026-12-19 (review questions closed).

## Why

Dronex is a portfolio project aimed at AI Full-Stack job openings (`docs/spec/roadmap.md`). Today an order has no goods:
the user picks one of six shops and an address, and pays a delivery fee that depends only on the distance
(`order_actions.plan`). There are no products, no cart and no stock.

M6b turns that into a full delivery cycle: find a product, see which shops have it and how many are left, fill a cart,
check out, pay, watch the drone. The reason is not a nicer shop. It is the engineering an interviewer asks about and
plain CRUD does not show: transactions, concurrent access to the last item, reservations that expire, checks on the
server, errors a user can act on. And the assistant stops being a separate toy: it searches real stock through tools and
fills the cart, with a button that confirms it.

What an employer should see in the demo: search "paracetamol" → three pharmacies with different prices and "4 left" →
add to the cart → check out → the server refuses because "another buyer" took the last pack, the rest of the cart is
intact → fix the cart → pay → the drone flies. And in the chat: "Is there paracetamol nearby?" → an answer from real
stock → "Add one pack from the first one" → a card with a button.

The reference for the catalog's flow is tabletki.ua (product first: search or catalog → product → "find in pharmacies"
→ a list of pharmacies with price and stock), in the Dronex design, not theirs.

## Owner's decisions (2026-12-19)

- **The assistant searches products and stock, and adds a product to the cart only after a button.** It never checks
  out and never pays. This widens the decision of 2026-12-17 (the agent only changes addresses and cancels orders);
  M6 itself keeps its two actions.
- **A pharmacy chain plus the other shops.** Meds Pharmacy and two new pharmacies sell one shared list of about 15
  products, each with its own stock and price. The other five shops get 4–6 products of their own. About 40 products.
- **Product first, as on tabletki.ua**, in our design.
- **Goods are taken at checkout.** The cart holds nothing. An unpaid order holds its goods for 15 minutes.
- **Two users who check out the last item at the same moment: one gets the order, the other a refusal** that names
  the product. This is the main case of the milestone.
- **A demo guest has their own shelves** (as they have their own drones, ADR 0004); registered users share shelves.
  A demo-only button "another buyer took it" shows the refusal live.
- **Stock is computed from orders**, nothing stores "free" (the approach of `fleet.py`). See Approaches.
- **Products have variants.** Clothes: size and color. Food: quantity only (a box size where it is sold in boxes).
  Medicine: the pack, sometimes a flavour. Pet goods: the weight of food, size and color of accessories.
  Electronics: color, length or capacity. Every line has a quantity.
- **An unpaid order can be cancelled with a button.** No money moves and its goods are free at once.
- **Product images are free stock photos** (Unsplash, its free licence), one per product, with the list of sources
  kept in the repository. Nothing is copied from shops: not photos, not descriptions.

## Goals

- A catalog with search and the five existing categories; a product screen that lists the shops that sell it with
  price and what is left.
- A cart on the server: products of one shop, quantities, the current stock of every line.
- Checkout takes the goods for all lines or refuses and says which lines failed and how many are left.
- The order holds its goods for 15 minutes unpaid, for as long as a mono invoice is open, and for good once paid.
  A cancel or an expired hold gives the goods back with no extra step.
- The order's total is goods + delivery + taxes − promo, paid in the provider's test mode as today.
- The assistant: `find_products`, `get_cart`, and a confirmed action `add_to_cart`.

## Non-goals

- A shop screen (a shop's own catalog page), filters other than the category, sorting, favourites, a shopping list.
- Prescription medicines, instructions, analogues, medical advice. Product names are generic ("Paracetamol 500 mg"),
  with no brands.
- A weight or size limit of a parcel.
- Partial cancel or partial refund; changing the goods of an order after checkout.
- Several shops in one order (one drone leaves from one shop).
- An admin screen for stock. Shelves are filled by the seed.
- Checkout or payment by the assistant. New tools in the local MCP server (M6.8 stays as it is).
- A full-text or vector search of products: about 40 rows are searched by name with `ILIKE`.

## Anti-goals

- Two orders for one last pack, under any timing. A negative stock.
- A hold that never ends because nothing released it.
- A demo guest who sees empty shelves because another guest bought everything with free test payments.
- A total the user pays that differs from the total they saw.
- The assistant putting something in the cart, or saying it did, without the button.

## Constraints

- Everything stays free; no new background worker. Time comes from `app/clock.py`.
- Payments only in the provider's test mode; no card data stored (CLAUDE.md).
- Colors, fonts and components only from `docs/design/README.md`; every screen in both themes, 375 px.
- The new screens are not in Figma: `design-agent` draws mockups, the owner approves them before the screens are built.
- In production the assistant still works for demo accounts only; tools never give the model a stored address.
- The lock order in `docs/security/threat-model.md` gets one more level and stays one global order (see below).

## Approaches

How to count what is left on a shelf. The owner picked the first.

1. **Computed from orders (picked).** A shelf row stores how many units the shop has in total. Available = that total
   minus the units in orders that hold goods. Checkout locks the shelf rows, counts, and creates the order or refuses.
   Nothing gives goods back: a cancelled order and an expired hold simply stop counting. No release step, so no worker
   and no double release. It is how drones already work. Cost: a sum over order lines at every check, unnoticeable at
   this size.
2. **A counter on the shelf.** `quantity = quantity − n WHERE quantity >= n` at checkout, `+ n` on expiry or cancel.
   Reads are cheaper, but somebody has to run the release (without a worker: on the next request that passes by), and
   it needs a guard against releasing twice. More states and more places to be wrong.
3. **Optimistic, with a version on the shelf row and a retry.** Another technique to show, but retries of a cart with
   several lines are tangled, and the whole project already works on row locks with a written lock order.

## Design

### Data

Five tables. Exact columns are the builder's; the meaning is fixed.

- **`products`**: name, category (one of the five existing shop categories), a short description, one image, and the
  names of its options in order (`["Size", "Color"]`, or none).
- **`variants`**: what is actually sold and counted: a product plus a value for each of its options
  (`{"Size": "M", "Color": "Navy"}`). A product with no options has exactly one variant, so the code has one path
  for every category. One image per product, not per color (my call).
- **`stock`** (a shelf row): shop, variant, `user_id` (null: the shared shelves of registered users; else a demo
  account's own, deleted with it, as `drones.user_id`), price, quantity (the total, see below). Unique per
  (shop, variant, owner). The price lives here because the same product costs differently in different pharmacies
  and a bigger pack costs more.
- **`cart_items`**: user, shelf row, quantity. A user has one cart; all its lines belong to one shop.
- **`order_items`**: order, shelf row, quantity, and a snapshot of the product name, the variant's label
  ("M · Navy") and the unit price at checkout.

`orders` gets the goods total and `held_until`. `amount` stays the delivery fee and `taxes` the tax on it, so promos
("% on delivery") and the address change keep working as they do. **Product prices include tax** (my call: one more
tax line would change every payment screen for no gain). `payments.total_usd` becomes goods + delivery − discount +
taxes; a refund is still the full payment.

Orders created before M6b have no lines and are shown as today.

### Stock rule

An order **holds** its goods when it is `paid`, or `pending` (a mono invoice is open), or `unpaid` with
`now < held_until`. `cancelling`, `cancelled` and an unpaid order past `held_until` hold nothing.

`available(shelf row) = quantity − Σ quantity of the lines of holding orders on that row`.

Delivered orders keep counting: those goods are gone. So `quantity` is "delivered to the shop in total", and
`seed --catalog`, which already runs at every production start, tops the shared shelves up to their base level
(my call: this is the whole restocking).

**Whatever takes goods or makes a hold last longer holds the locks of the shelf rows it touches, taken in id order,
and reads the clock after it has them. Whatever gives goods back needs no shelf lock.** Taking or prolonging:
checkout, and the first step of every payment (below). Giving back: a cancel, an expired hold, a failed or expired
mono invoice. A concurrent reader may see slightly less than there is, never more. No network call is made while
shelf locks are held.

Lock order, added to the threat model: the users row, then an order, then shelf rows by id, then the fleet.

### Cart

- `GET` the cart: lines with the product, the price, the quantity and what is available now, the shop, the goods total.
- Add, change the quantity, remove a line, empty the cart. A quantity is 1–10, a cart has at most 20 lines (my call).
- Adding a product of another shop is refused with a code the screen turns into "Replace the cart from <shop>?";
  the same call with `replace` empties the cart first.
- Adding does not hold goods and does not fail when the shelf has fewer: the cart shows "only 2 left" on that line,
  and checkout is disabled until the cart fits. A demo guest's cart can only hold the guest's own shelf rows, a
  registered user's only shared ones.
- The add itself lives in one function that the product screen's button and the assistant's action both call (as
  `order_actions` does for orders).

### Checkout

`POST /api/orders/quote` and `POST /api/orders` take the address only; the shop and the lines come from the cart.

- Quote: goods, delivery, taxes, total, flight minutes, takeoff estimate. It takes nothing. The address change of an
  existing unpaid order (`AddressChange.tsx`) keeps its own delivery quote for that order's shop.
- Creating orders gets an attempt limit per user (`app/limits.py`; the numbers are the builder's) and a row in the
  threat model: without it one registered account could keep the shared shelves held by checking out and never paying.
- Create, in one transaction: lock the shelf rows of the cart in id order, count, and either refuse or insert the
  order with its lines (`held_until = now + 15 min`) and empty the cart.
- A refusal is `409` with a code and the list of lines that do not fit, each with what is available. Nothing is taken,
  the cart is untouched. Checkout step 3 shows those lines in place and offers "Set to 2" or "Remove" on each; the
  address stays as typed (the owner approved this with the mockups on 2026-12-19, instead of marking them on the cart
  screen).
- The `Idempotency-Key` keeps working: a repeat with the same key gives back the order it made, also after the cart
  was emptied by that first call.
- An empty cart is `422`.

### Paying, expiry, cancel

- **Every payment starts by re-arming the hold**, in a short transaction of its own: lock the order, lock its shelf
  rows, read the clock. If the hold is over, count again: when the goods no longer fit, answer `409` with the same code
  and list as checkout, and the order stays unpaid. Otherwise set `held_until = now + 15 min` and commit. Only then
  does the payment itself run, as today (the mono call included, with no shelf lock). Without this step a payment
  that reads "the hold is alive" a moment before it ends, and commits a moment after, would race a checkout that
  already saw the hold as over (found by the review of this document; my call).
  So pressing Pay prolongs a hold; the existing payment limits bound how often.
- **Cancelling an unpaid order.** "Cancel order" on an order that awaits payment makes it `cancelled`: no payment row,
  no refund, and it stops holding at that moment (no shelf lock, it only gives back). An order with an open mono
  invoice (`pending`) is refused as "being paid", as a second payment is today. A second press changes nothing.
  The screens say "Order cancelled. You were not charged", not the refund text of a paid cancel. Orders made before
  M6b can be cancelled the same way.
- When the goods no longer fit at payment, the order screen offers "Back to the cart": it cancels that order and puts
  its lines that are still available into the cart (my call), so the user cannot end up paying for both.
- The assistant's cancel (M6) stays for paid orders only; cancelling an unpaid order from the chat is not part of M6b.
- A pending order holds for as long as its mono invoice is open, with no time bound of its own. The invoice lives
  15 minutes (`INVOICE_VALIDITY_S`) and `reconcile()` closes it within about a minute after that, so "paid, but the
  goods are gone" cannot happen and no automatic refund is needed. Known limit (my call): if mono cannot be reached,
  those goods stay held until it can. Never selling one pack twice wins over a bounded hold here.
- Cancel before takeoff stays as it is: full refund. The goods are back the moment the order is `cancelling` or
  `cancelled`.
- The address change of an unpaid order does not touch the goods or `held_until`.
- The unpaid order shows the time left on its hold in the last minutes and "Reservation expired" after it.

### Demo guests

- "Try demo" copies the shelf rows for the guest (about 135 rows, deleted with the account a day later). The guest's
  seeded history gets order lines.
- A demo-only endpoint, refused with `403 demo_only` for others like the breakdown button: "another buyer took it".
  It lowers one of the guest's shelf rows so that a line of the cart no longer fits. The button is in the cart
  and on checkout step 3 ("Simulate: another buyer takes the last ones"): in the cart it makes the line say "Only N
  left" and Checkout inactive, on step 3 the next Confirm shows the refusal. It always hits the first line of the cart
  (`docs/design/m6b/`).
- The seed makes the states visible without the button: at least one product with 1–2 left in one pharmacy and one
  product that is out of stock in one pharmacy and available in another.

### Screens

All new or changed, mockups in both themes first:

1. **Catalog** (replaces step 1 of today's `/order`): a search field, category chips, product cards with the image,
   the name, "from $3.20" and "3 shops" or the shop's name.
2. **Product**: image, name, description, the options as chips (size, color, pack; none for a product without
   options), and "where to buy" for the chosen variant: shops with their address, price, what is left ("4 left",
   "Out of stock"), a quantity stepper and "Add to cart". A product of one shop shows that one row.
   The flight minutes to the address of the user's latest order are shown per shop when there is such an order
   (my call: the address is otherwise unknown before checkout).
3. **Cart**: the shop, lines with steppers and stock warnings, the goods total, "Checkout", the demo button. A cart
   entry with a count (units, not lines) on the catalog and product screens.
4. **Checkout** (today's steps 2–3 of `/order`): address, then goods + delivery + taxes + total, takeoff estimate,
   Confirm; the refusal state.
5. **Order and payment sheet**: the lines, the goods line in the total, the hold's time left, "Reservation expired".
6. **Chat**: the `add_to_cart` card (the `ActionCard` of M6.7) and an "Open cart" button under an answer.

Product images: the free stock photos listed in the appendix, stored in the repository at the sizes the screens need
(the builder's), with a credits file. No photo with a readable brand; replace one that turns out to have it.

### Assistant

- `find_products(query)`: products by name with their variants and, per shop, the price and what is available on
  the user's shelves. A short list (the limit is the builder's). The same search function as the catalog.
- `get_cart()`: the cart as the screen shows it.
- `propose_add_to_cart(product, variant, shop, quantity)`: a new kind `add_to_cart` in `assistant_actions` (M6.5).
  The variant must be one that `find_products` returned; when the user did not say the size or the color, the
  assistant asks instead of guessing. The server builds the card from its own data: product, variant, shop, price,
  quantity, and "replaces your cart from <shop>" when it does. On the button, `execute` calls the shared add function, which checks again; the result line says what is in
  the cart now. Adding holds no goods, so the card says the product is not reserved until checkout.
- The prompt and a test: asked to "buy" or "pay", the assistant explains that checkout and payment are done on the
  cart screen. No tool creates an order or pays.
- `delivery-rules.md` gets sections on goods, the 15-minute hold, out-of-stock at checkout, cancelling an unpaid
  order and what a cancel gives back, and the "what the assistant can do" section is updated; the rules index is rebuilt.
- `assistant_fake.py` gets scenarios for a product search and an add-to-cart card, for e2e.

### Order of work

M6 → M6b → M7 (my call, not yet confirmed by the owner): M7 measures, traces and films the assistant, so it should see
the final one. M7's plan is checked against the code again after M6b, as the process already requires.

Mockups can start at once. The backend of the catalog, cart and stock touches `models.py`, the migrations and
`routers/orders.py`, which M6 also changes: the plan decides whether those tasks wait for M6 or coordinate migration
numbers. The assistant tasks start only after M6 Tasks 5–7 are merged.

### Tests that must exist

- Two parallel checkouts of the last pack by two users: one order, one refusal; run at least 20 times. The same with
  more buyers than packs.
- Two carts with the same two products in the opposite order, checked out in parallel: no deadlock, 20 runs.
- A refusal takes nothing and leaves the cart as it was.
- A payment that starts just before the hold ends and a checkout by another user just after it: never two holding
  orders for the last pack, 20 runs.
- The hold: after 15 minutes of the test clock the goods are available to another user; the first user's payment is
  then refused, or goes through if the goods are still there.
- A pending mono order holds past `held_until`; a failed or expired invoice gives the goods back.
- A cancel before takeoff gives the goods back and refunds the full total, goods included.
- Cancelling an unpaid order: another user can check out its goods at once; no payment or refund row appears; a
  pending order is refused; "Back to the cart" leaves one cancelled order and a cart with the available lines.
- A demo guest's purchases do not change another guest's shelves or the shared ones.
- The "another buyer" button: `403` for a registered user; for a guest the next Confirm is refused.
- Three parallel presses of the `add_to_cart` button add the product once.
- e2e at 375 px: search → product → cart → checkout → pay → map; the refusal and its fix; the chat card.

## Left to the builder

Column names and indexes, endpoint paths of the cart, the code names of the refusals, the two new pharmacies'
coordinates (inside the service area), per-shop prices and quantities, the search limit, the limit numbers, whether
"add" of a variant already in the cart adds to its quantity, how the shelf copy for a guest is written, where
`held_until` is shown on existing cards, and the split into tasks.

## Appendix: proposed catalog

Shown to the owner on 2026-12-19, not yet approved line by line. Prices are realistic for the US and not copied from
a shop; names are generic; descriptions are ours. Base prices: each pharmacy differs by about ±10 %.

**Pharmacies** (Meds Pharmacy and two fictional ones, for example Tribeca Care Pharmacy and Seaport Drugstore; one
shared list):
Paracetamol 500 mg (10 / 20 tablets, $3.20 / $5.40) · Ibuprofen 200 mg (10 / 20 tablets, $3.90 / $6.50) ·
Aspirin 325 mg (20 tablets, $4.10) · Cetirizine 10 mg (10 tablets, $5.60) · Vitamin C 500 mg (30 tablets, $6.90) ·
Vitamin D3 1000 IU (60 softgels, $8.50) · Throat lozenges (Honey-lemon / Mint, $3.80) · Saline nasal spray 30 ml
($4.90) · Cough syrup 120 ml ($7.20) · Antacid chewables (24 tablets, $4.60) · Oral rehydration salts (10 sachets,
$5.90) · Adhesive bandages (20 / 40 strips, $2.90 / $4.80) · Antiseptic spray 50 ml ($5.30) · Digital thermometer
($9.90) · Hand sanitizer gel 100 ml ($2.50).

**American Eagle**: Classic crew T-shirt (S / M / L / XL · White / Black / Navy, $19) · Slim fit jeans
(30 / 32 / 34 · Indigo / Black, $49) · Hoodie (S / M / L · Grey / Olive, $45) · Baseball cap (Black / Beige, $18) ·
Crew socks, 3 pairs (M / L, $12).

**DXL**: Oxford shirt (XL / 2XL / 3XL · White / Light blue, $55) · Knit sweater (XL / 2XL / 3XL · Cream / Grey, $49) ·
Chino pants (40 / 42 / 44 · Khaki / Navy, $59) · Leather belt (44 / 48 · Brown / Black, $32).

**Colson Patisserie**: Butter croissant ($3.75) · Pain au chocolat ($4.25) · Almond croissant ($4.75) · Lemon tart
($6.50) · Sourdough baguette ($4.00) · Macarons (box of 6 / 12, $15 / $28).

**Pet Supplies Plus**: Dry dog food, chicken (2 kg / 5 kg, $14 / $29) · Dry cat food, salmon (1.5 kg / 4 kg,
$12 / $26) · Clumping cat litter 5 kg ($11) · Dog chew treats 200 g ($7.50) · Dog leash (S / M / L · Red / Black,
$16) · Cat toy mice, set of 3 ($6).

**Samsung Service Center**: USB-C fast charger 25 W (White / Black, $19) · USB-C cable (1 m / 2 m, $9 / $13) ·
Wireless earbuds (White / Graphite, $79) · Power bank 10,000 mAh (Beige / Grey, $29) · Wireless charging pad 15 W
($35) · USB flash drive (64 GB / 128 GB, $12 / $19).

### Photos

Picked on 2026-12-19 from Unsplash's free photos; the owner saw them as one sheet. A photo's page is
`https://unsplash.com/photos/<id>`. Two products were renamed to fit what free photos exist (Hoodie, Knit sweater).

| Product | Unsplash id |
|---|---|
| Paracetamol 500 mg | `jwWtZrm67VI` |
| Ibuprofen 200 mg | `EWd4AthoQ8Y` |
| Aspirin 325 mg | `rtmUqEq4YAs` |
| Cetirizine 10 mg | `f3nhHbL9EDo` |
| Vitamin C 500 mg | `6IfOjsRKtCg` |
| Vitamin D3 1000 IU | `przZDqzZKpk` |
| Throat lozenges | `2D0igAaYNpg` |
| Saline nasal spray | `REYb3IaZjj4` |
| Cough syrup | `BOIP6fvL6AE` |
| Antacid chewables | `uCNJs9v6lKE` |
| Oral rehydration salts | `iYWf4PEd-lI` |
| Adhesive bandages | `rKJoUsqmSs4` |
| Antiseptic spray | `mPkTQZq9Ork` |
| Digital thermometer | `iaHZUC69YHA` |
| Hand sanitizer gel | `WIYtZU3PxsI` |
| Classic crew T-shirt | `acn5ERAeSb4` |
| Slim fit jeans | `9yoXrG6Er_g` |
| Hoodie | `a_KC8ocB650` |
| Baseball cap | `2loKxdi6Hmo` |
| Crew socks | `YHmZBuNCLvQ` |
| Oxford shirt | `iNvK2Xmpx8o` |
| Knit sweater | `xEraWP_ZRGU` |
| Chino pants | `jC7nVH_Sw8k` |
| Leather belt | `eNEa7Gsfzzs` |
| Butter croissant | `VzUE5RtCuBA` |
| Pain au chocolat | `t7jTtJ9iyUE` |
| Almond croissant | `6TOCyFfDN9Q` |
| Lemon tart | `aX_ljOOyWJY` |
| Sourdough baguette | `6c65NYGVv5k` |
| Macarons | `h5oXJrovRbE` |
| Dry dog food | `Qvbr5Uxgz_Q` |
| Dry cat food | `1V1xzKSqR14` |
| Clumping cat litter | `jyGLSds74D4` |
| Dog chew treats | `w6elADh_jww` |
| Dog leash | `VehdYPKnX8Y` |
| Cat toy mice | `paMPXoWB2Zk` |
| USB-C fast charger | `CLMmcaiyeeY` |
| USB-C cable | `4xMAiJZPQXI` |
| Wireless earbuds | `6V5vTuoeCZg` |
| Power bank | `VC3thtpgDxo` |
| Wireless charging pad | `iE-MsY-8vEw` |
| USB flash drive | `SWq62rC4E2o` |
