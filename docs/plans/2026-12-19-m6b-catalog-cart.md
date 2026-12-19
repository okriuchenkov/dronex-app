# M6b: Catalog, cart and stock

> **For agents:** `task-planner` cuts the tasks into GitHub issues; each `### Task` is done by `dev-agent` in its own worktree, then by `review-agent` and `qa-agent`, see `docs/process/task-workflow.md`. Steps are `- [ ]` checklists. Before coding, use the `ponytail` skill. A task’s `Blocked by` and `Labels` lines are copied into the issue as is. The coordinator runs tasks with 🔒 in the heading on Opus.

> **Size.** This milestone is about 1.7 times M6 (15 tasks against 9). If it has to be cut, the clean line is: **M6b** = Tasks 1–11 and 15 (catalog, cart, stock, screens, rollout), **M6c** = Tasks 12–14 (the assistant on the catalog: tools, rules text, chat card) with its own short rollout. The plan below is not cut.

**Goal:** a user finds a product, sees which shops have it and how many are left, fills a cart, checks out and pays; two buyers never get the last pack; the assistant searches stock and adds to the cart after a button.

**Start when:**

- **Now:** Task 1 (mockups) and Task 2 (photos). They touch no code.
- **Task 3 may start now**, but it is simpler after M6.6 (#231, PR #264) is merged. Task 3 puts its classes at the end of `models.py` and its endpoints in a new `routers/catalog.py` (#264 changes `routers/shops.py`), so the only real clash is the migration number: #264 holds `0017`. Task 3 takes the next free number on `main` when it starts; whichever of the two merges second renumbers its file and fixes `down_revision`. After #231 is merged no remaining M6 task (#232 chat screen, #233 MCP, #234 rollout) touches `models.py`, the migrations, `routers/orders.py`, `order_actions.py` or `payments.py`, so Tasks 3–11 then run without M6 conflicts.
- **The assistant tasks (12–14) start only after M6 Tasks 5–7 are merged** (#230 is merged; #231 and #232 must be). Task 15 also waits for the M6 rollout (#234), which takes ADR number `0005`.

**Owner’s decisions (2026-12-19, in the spec):** products with variants (size, color, pack…), one shared pharmacy list in three pharmacies with their own price and stock, the other five shops with 4–6 products each; product first, as on tabletki.ua; goods are taken at checkout, the cart holds nothing, an unpaid order holds its goods for 15 minutes; of two buyers of the last pack one gets the order, the other a refusal that names the product; demo guests have their own shelves and a demo-only “another buyer took it” button; stock is computed from orders; an unpaid order can be cancelled; free Unsplash photos; the assistant searches and adds to the cart only after a button, and never checks out or pays.

**Tech stack:** FastAPI, SQLAlchemy async, PostgreSQL 17 row locks, Alembic, pydantic-ai, LangGraph (the M6 action graph), Next 16, CSS Modules, Playwright.

**Spec:** `docs/spec/2026-12-19-m6b-catalog-cart-design.md`. The owner approved the spec and this plan on 2026-12-19, uncut (one milestone, no M6c). Every decision there is settled; this plan pins what the spec left to the builder. The code was read at `1b30e12` (`main`, 2026-12-19) with PR #264 (M6.6) open.

**What M6 means for this plan** (checked at `1b30e12` and PR #264):

- The last migration on `main` is `0016_assistant_actions`; #264 adds `0017_assistant_message_action`. Tasks 3 and 12 add migrations; each takes the next free number when it starts and fixes `down_revision` if another one lands first.
- `order_actions.cancel` cancels paid orders and is what the M6 action graph runs. The cancel of an unpaid order is a **separate** function (`cancel_unpaid`), so the assistant still cancels paid orders only (spec, “Paying, expiry, cancel”).
- `assistant_actions.kind` has a check `('change_address','cancel')` and `assistant_messages.button` a check `('live_map','order')`. Task 12 widens both; read #264’s `0017` first, it may already touch these.
- ADR `0005` is taken by M6.9 (`0005-agent-actions-and-rag.md`). Task 15 takes the next free number.

## How it works

- **A shelf row** (`stock`) is one shop’s offer of one variant: price and `quantity`, the units delivered to the shop in total. Nothing stores “free”.
- **An order holds its goods** while `payment_status` is `paid` or `pending`, or `unpaid` with `now < held_until`. `available = quantity − Σ quantity of the lines of holding orders on that row`.
- **Taking or prolonging** (checkout, the re-arm before a payment, the demo “another buyer”): lock the shelf rows with `SELECT … FROM stock WHERE id IN (…) ORDER BY id FOR UPDATE`, **then** read `clock.now()`, **then** count in a separate statement, then write. **Giving back** (cancel, expired hold, failed or expired mono invoice, cancel before takeoff, account deletion) is only a status or time change and takes no shelf lock. No network call while shelf locks are held.
- **The cart lock** is the user’s row: `SELECT … FROM users WHERE id = :me FOR NO KEY UPDATE`. It does not conflict with the `FOR KEY SHARE` that inserts referencing `users` take, and it serialises the user’s own cart changes and checkouts.
- **Lock order** (one global order, added to the threat model): the `users` row → an order → shelf rows by id → the fleet.

| Path | Locks, in this order |
| --- | --- |
| Cart change | user |
| Checkout | user → shelf rows |
| Re-arm before a payment (own transaction, commits) | order → shelf rows |
| Payment (as today, after the re-arm committed) | order → fleet |
| Cancel paid / cancel unpaid | order |
| Back to the cart | user → order |
| Demo “another buyer” | user → one shelf row |
| Account deletion (as today) | user `FOR UPDATE` → orders `NOWAIT` |

## Order of work

| Task | What | Blocked by |
| --- | --- | --- |
| 1 | Mockups of the new screens | none |
| 2 | Product photos and credits | none |
| 3 | Catalog data, shelves and search | none (see Start when) |
| 4 | 🔒 Cart | 3 |
| 5 | 🔒 Checkout takes goods under shelf locks | 4 |
| 6 | 🔒 Paying, the hold, cancelling an unpaid order | 5 |
| 7 | 🔒 Demo guests: seeded lines and “another buyer” | 5 |
| 8 | Screens: catalog, product, cart | 1, 2, 4 |
| 9 | Screens: checkout, refusal, the switch | 1, 6, 7, 8 |
| 10 | Screens: order lines, hold, cancel, back to the cart | 1, 9 |
| 11 | Remove the delivery-only checkout | 9 |
| 12 | 🔒 Assistant: catalog tools and `add_to_cart` | 4, #231, #232 |
| 13 | Delivery rules for goods | 6, 12 |
| 14 | Chat screen: `add_to_cart` card, Open cart | 1, 9, 12, #232 |
| 15 | 🔒 Deployment, production check, documents | 10, 11, 13, 14, #234 |

Tasks 1, 2 and 3 can run in parallel; then 6 and 7, and 8 next to them.

**Keeping `main` deployable.** Render deploys the API on merge (`start-prod.sh`: migrations, `seed --catalog`, rules), Vercel deploys the frontend separately, so every backend task must keep the live frontend working:

- Tasks 3–7 only add: new tables, new endpoints, new optional fields in `OrderOut` and `QuoteOut`. `POST /api/orders` and `POST /api/orders/quote` keep accepting `{shopId, address}` (the delivery-only order, no lines, no hold) next to the new `{address}` that takes the cart.
- Task 8 adds screens under new routes (`/catalog`, `/catalog/[id]`, `/cart`) that nothing links to yet.
- Task 9 switches: the home screen’s new-order link goes to `/catalog`, `/order` redirects there, the checkout is `/checkout`. e2e specs that walk the old shop step move to the new flow in the same PR; `tests/helpers.ts` `newOrder` (API, old shape) keeps working.
- Task 11, after Task 9 is live on Vercel, removes `shopId` from `POST /api/orders` and moves the backend test helpers and `newOrder` to the cart. `POST /api/orders/quote` keeps `{shopId, address}` for good: the address change of an unpaid order (`AddressChange.tsx`) quotes delivery for that order’s shop (spec, “Checkout”).

## Global Constraints

- Everything stays free. No new npm or Python packages, no background worker. Time comes from `app/clock.py`; tests use the `clock` fixture.
- Payments only in mono’s test mode; agents never call the real mono API. No card data stored.
- `HOLD = 15 minutes` (one constant in `app/stock.py`); a line’s quantity is 1–10; a cart has at most 20 lines, all from one shop.
- Product names are generic with no brands; descriptions are ours; nothing is copied from shops. Prices include tax: `orders.taxes` stays the tax on delivery.
- `payments.total_usd` = goods + delivery − discount + taxes. A promo still discounts delivery only. A refund is still the full payment.
- Colours, fonts and components only from `docs/design/README.md`; every screen in both themes at 375 px.
- Tools never give the model a stored address. In production the assistant stays open to demo accounts only.
- Never copy, read or print `.env*` files. Do not touch the `dronex-*` containers, `docker compose`, ports 3000/8000 or the `dronex` database.
- `src/api/schema.d.ts` changes only through `npm run gen:api`.
- Checks before the PR: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, and the e2e specs the change touches (`docs/process/task-workflow.md`). CI must be green.
- Every parallel test below asserts the stock invariant with one helper in `backend/tests/helpers.py`, `assert_never_oversold(db)`: for every shelf row, Σ quantity of holding lines ≤ `quantity`.

## Review Focus

1. The seed changes a price while a user has the product in the cart or in an unpaid order. The cart shows the new price; the order keeps the price it was checked out with, and the payment charges that → test in Task 5.
2. `seed --catalog` runs while checkouts go on (Render starts the new instance before the old one stops). The top-up only raises `quantity`, so no shelf is ever oversold → test in Task 5.
3. A demo guest posts a shelf row id of the shared shelves (or a registered user one of a guest’s). The cart answers `404`, as for an unknown id → test in Task 4.
4. A registered user with an unpaid order deletes the account. The goods are free for others at once → test in Task 6.
5. “Another buyer” on a line whose shelf has less than the line already. It never makes the stock negative and never touches holding orders → test in Task 7.

## Tasks

### Task 1: Mockups of the new screens

**Blocked by:** —

**Labels:** type:design, needs-design

**Goal:** the owner approves every new screen and state before it is built.

**Files:**

- Create: `docs/design/m6b/index.html`, `docs/design/m6b/notes.md`

**Steps:**

- [ ] Catalog: search field, the five category chips, product cards with the image, the name, “from $3.20” and “3 shops” or the shop’s name; a cart entry with a count; empty search result.
- [ ] Product: image, name, description, option chips (size, color, pack; none for a product without options), “where to buy” for the chosen variant: shop, address, price, “4 left” / “Out of stock”, flight minutes when the user has an earlier order, a quantity stepper and “Add to cart”. A product of one shop shows one row. The “Replace the cart from <shop>?” dialog (`ConfirmDialog`).
- [ ] Cart: shop, lines with steppers, “only 2 left” on a line that does not fit, “Out of stock”, the goods total, “Checkout” disabled until the cart fits, the empty cart (`EmptyState`), and the demo action “Simulate: another buyer takes the last ones”, marked as a demo like “Simulate a breakdown” (`docs/design/m5d/`). Say which line it hits.
- [ ] Checkout (today’s steps 2–3 of `/order`, `docs/design/m2-order-delivery/`): address, then goods + delivery + taxes + total, takeoff estimate, Confirm; the refusal state with the lines that failed, each with “Set to 2” and “Remove”.
- [ ] Order and payment sheet: the lines, the goods line in the totals, the hold’s time left in its last 5 minutes, “Reservation expired”, “Cancel order” on an unpaid order with its confirmation, “Order cancelled. You were not charged”, the refusal at payment with “Back to the cart”. The home card of an unpaid order with the same hold note.
- [ ] Chat: the `add_to_cart` card in the style of `docs/design/m6/` (product, variant, shop, price, quantity, “Not reserved until checkout”, “Replaces your cart from <shop>” when it does; states busy, done, declined, expired, refused) and an “Open cart” button under an answer.
- [ ] Use the photos from `public/products/` if Task 2 is merged, otherwise neutral boxes of the same size.

**Acceptance criteria:**

- [ ] Every state above is shown in the dark and in the light theme at 375 px
- [ ] Only tokens from `docs/design/README.md` are used
- [ ] `notes.md` lists the exact texts of all states and the image sizes the screens use
- [ ] The owner approved the mockups (`design:approved`)

**How to verify:** open `docs/design/m6b/index.html`.

### Task 2: Product photos and credits

**Blocked by:** —

**Labels:** type:chore

**Goal:** one free photo per product in the repository, with its source.

**Files:**

- Create: `public/products/<slug>.jpg` (42 files), `docs/product-photos.md`

**Steps:**

- [ ] Download exactly the 42 Unsplash ids of the spec’s appendix (the owner saw them as one sheet). No other source.
- [ ] Before using a photo, check that its page says it is free under the Unsplash License (not Unsplash+).
- [ ] Crop to a square, 800 × 800, JPEG quality about 80, metadata stripped (`sips` on macOS, nothing installed). `next/image` makes the smaller sizes.
- [ ] Look at every photo. One that shows a readable brand or logo is replaced by another free Unsplash photo; the replacement is listed.
- [ ] `docs/product-photos.md`: product, file, Unsplash id, author, page URL, licence, and the date.
- [ ] The slug is the product name in kebab case (`paracetamol-500-mg.jpg`); Task 3 uses the same names.

**Acceptance criteria:**

- [ ] 42 files, each under 150 KB, all 800 × 800
- [ ] No readable brand in any photo
- [ ] Every file has a line in the credits

**How to verify:** open `public/products/` and the credits side by side.

### Task 3: Catalog data, shelves and search

**Blocked by:** —

**Labels:** type:feature

**Goal:** products, variants and shelves exist in every database, and the API lists them with what is left on the user’s shelves.

**Files:**

- Create: `backend/app/stock.py`, `backend/app/catalog.py`, `backend/app/routers/catalog.py`, `backend/tests/test_catalog.py`, the next Alembic migration
- Modify: `backend/app/models.py`, `backend/app/seed_data.py`, `backend/app/seed.py`, `backend/app/demo.py`, `backend/app/main.py`, `backend/tests/test_seed.py`, `backend/tests/test_demo.py`, `src/api/schema.d.ts`

**Steps:**

- [ ] Failing tests first.
- [ ] One migration for the whole milestone’s data: `products` (`name` unique, `category` with the shops’ check, `description`, `image`, `options` JSONB list), `variants` (`product_id`, `values` JSONB, `label` like “M · Navy”, “10 tablets”, or empty; unique per product and values), `stock` (`shop_id`, `variant_id`, `user_id` null or a demo account’s with `ON DELETE CASCADE`, `price` Numeric(10,2), `quantity` ≥ 0; unique `(shop_id, variant_id, user_id)` with `NULLS NOT DISTINCT`), `cart_items` (`user_id` cascade, `stock_id`, `quantity` 1–10, unique `(user_id, stock_id)`), `order_items` (`order_id` cascade, `stock_id` NO ACTION and indexed, `quantity`, `product`, `variant`, `unit_price`), and `orders.goods_total` (default 0) and `orders.held_until` (nullable). Checks in the database: quantities, the category.
- [ ] A product without options has exactly one variant with empty values.
- [ ] `seed_data.py`: the catalog of the spec’s appendix, two new shops `Tribeca Care Pharmacy` (“Duane St & Hudson St”, −74.0086, 40.7171) and `Seaport Drugstore` (“South St & Peck Slip”, −74.0011, 40.7076), both inside the service area. Pharmacy prices: Meds Pharmacy the base, Tribeca Care ×1.08, Seaport ×0.93, rounded to cents. Base quantity 30 a row for pharmacies, 20 for other shops. Showcase rows (spec, “Demo guests”): Paracetamol 500 mg · 10 tablets: Meds 12, Tribeca 4, Seaport 25; · 20 tablets: Seaport 2; Ibuprofen 200 mg · 20 tablets: Meds 0 (the other two 30).
- [ ] `seed_catalog`: upsert products and variants by name and values, insert missing shared shelf rows, update prices, and top up: one `UPDATE stock SET quantity = GREATEST(quantity, base + Σ counting lines)` per row, which never lowers a quantity. Nothing is deleted.
- [ ] `stock.py`: `HOLD`, `holding(now)` (the SQL condition of the spec’s stock rule, the one place it is written), `available(db, stock_ids, now, exclude_order=None) -> dict[UUID, int]`, `lock(db, stock_ids) -> list[Stock]` (ids sorted, `ORDER BY id FOR UPDATE`, `populate_existing`), `shelf_owner(user) -> UUID | None` (a demo account its own id, everyone else `None`, as `fleet.owner`).
- [ ] “Try demo” (`demo.create`): one multi-row insert of the guest’s shelf rows from the seed data at base quantities (about 135 rows). They go with the account (cascade).
- [ ] `catalog.search(db, user, q, category, limit)`: `ILIKE` on the name, the user’s shelves only. `catalog.product(db, user, product_id)`: variants, and per variant the offers: stock id, shop (id, name, address), price, available, and flight minutes from the shop to the address of the user’s latest order (null without one).
- [ ] `GET /api/products?q=&category=` → `[{id, name, category, image, fromPrice, shopCount, shopName}]` (`shopName` only when one shop sells it; a product with no stock anywhere is listed). `GET /api/products/{id}` → the product with `options`, `variants` and their `offers`. Unknown id: 404. Limit 50.

**Acceptance criteria:**

- [ ] `seed --catalog` twice gives the same rows; a second run lowers no quantity
- [ ] The top-up raises a quantity below the base level and leaves a higher one as it is
- [ ] A demo guest sees only its own shelves, a registered user only the shared ones
- [ ] Paracetamol lists three pharmacies with three prices; the showcase rows say 4, 2 and 0 left
- [ ] The migration goes up on a database with orders (they keep `goods_total` 0 and no lines) and down again
- [ ] Deleting a demo account with its shelves works (`cleanup.run`)
- [ ] `test_user_fks_are_the_database_ones` passes

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_catalog.py tests/test_seed.py tests/test_demo.py`

### Task 4: 🔒 Cart

**Blocked by:** Task 3

**Labels:** type:feature, security

**Goal:** a cart on the server, of one shop, changed only by its owner, that holds nothing.

**Files:**

- Create: `backend/app/cart.py`, `backend/app/routers/cart.py`, `backend/tests/test_cart.py`
- Modify: `backend/app/main.py`, `backend/app/errors.py`, `src/api/schema.d.ts`

**Steps:**

- [ ] Failing tests first.
- [ ] `cart.lock(db, user)`: the user’s row `FOR NO KEY UPDATE`. Every change takes it first and commits at the end.
- [ ] `cart.add(db, user, stock_id, quantity, replace=False) -> CartOut`: the one function the product screen and the assistant both call. The shelf row must be on the user’s shelves (`shelf_owner`), otherwise 404. Another shop’s line in the cart: `409` with code `cart_other_shop` and the message “Your cart has items from <shop>”, unless `replace`, which empties the cart first. A variant already in the cart adds to its quantity; over 10 is `422`. A 21st line is `422`. Adding never checks or holds stock.
- [ ] `GET /api/cart` → `{shop, lines: [{id, stockId, productId, product, variant, image, unitPrice, quantity, available}], goodsTotal, fits}`; `fits` is false when a line wants more than is available.
- [ ] `POST /api/cart/items` `{stockId, quantity, replace}`, `PATCH /api/cart/items/{id}` `{quantity}`, `DELETE /api/cart/items/{id}`, `DELETE /api/cart`. Each answers the cart. Another user’s line id: 404.
- [ ] `ApiError` gets an optional `extra: dict` merged into the JSON body (Task 5 sends `lines` in it).

**Acceptance criteria:**

- [ ] Quantity 0, 11, −1, 1.5 and a 21st line are refused with `422`; the cart is unchanged
- [ ] A guest posting a shared shelf row, and a registered user posting a guest’s: `404`
- [ ] Another shop: `409 cart_other_shop`; the same call with `replace` leaves only the new line
- [ ] A line on a shelf with 2 left and quantity 3 is accepted, shows `available: 2`, and `fits` is false
- [ ] Ten parallel adds of the same variant by one user end with one line and the right quantity
- [ ] Deleting the account deletes its cart

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_cart.py`

### Task 5: 🔒 Checkout takes goods under shelf locks

**Blocked by:** Task 4

**Labels:** type:feature, security

**Goal:** a checkout takes every line of the cart or nothing, and the last pack goes to one buyer only.

**Files:**

- Create: `backend/tests/test_checkout.py`
- Modify: `backend/app/order_actions.py`, `backend/app/routers/orders.py`, `backend/app/payments.py`, `backend/tests/helpers.py`, `backend/tests/test_orders.py`, `src/api/schema.d.ts`

**Steps:**

- [ ] Failing tests first, the parallel ones first of all.
- [ ] `order_actions.checkout(db, user, address, key) -> Order`: `cart.lock` → replay by the idempotency key (the same key gives back its order, also after the cart was emptied; another address gives `409` as today) → read the cart (empty: `422` code `cart_empty`) → `plan()` for the cart’s shop → `stock.lock` of the cart’s shelf rows → `now = clock.now()` → `stock.available` in its own statement → refuse, or insert the order with its lines (snapshot of product name, variant label, unit price), `goods_total`, `held_until = now + HOLD`, empty the cart, commit.
- [ ] A refusal is `409` with code `out_of_stock`, the message “Some items are no longer available” and `lines: [{stockId, product, variant, requested, available}]`. Nothing is written; the cart stays.
- [ ] `POST /api/orders`: `{address}` → `checkout`. `{shopId, address}` stays the old delivery-only order until Task 11. `POST /api/orders/quote`: `{address}` → goods + delivery + taxes + total of the cart, no lock, takes nothing; `{shopId, address}` stays as it is (goods 0).
- [ ] Limit on creating orders, both shapes, before `cart.lock` (`limits.hit` commits): `CHECKOUT = Rule("checkout", 20, 1 hour)` per user and `CHECKOUT_IP = Rule("checkout_ip", 60, 1 hour, per_ip=True)`. Refused checkouts count. A replay counts too.
- [ ] `payments.total_usd` = `goods_total + amount − discount + taxes`. `OrderOut` and `QuoteOut` get `goods`; `OrderOut` gets `heldUntil` and `lines` (`Order.items`, `selectin`).

**Acceptance criteria:**

- [ ] Two users check out the last pack in parallel: one order, one `409 out_of_stock` naming it. Run 20 times
- [ ] Five users, three packs: three orders, two refusals, never oversold. Run 20 times
- [ ] Two carts with the same two products in opposite order, checked out in parallel: no deadlock, both succeed or one is refused. Run 20 times
- [ ] A refusal takes nothing and leaves the cart as it was
- [ ] Two parallel checkouts with one key: one order; a third call after the cart is empty gives the same order
- [ ] Empty cart: `422 cart_empty`; the 21st checkout in an hour: `429 checkout`
- [ ] A price changed by the seed after checkout: the order keeps its price and the payment charges it
- [ ] `seed_catalog` running in parallel with checkouts of the last packs: `assert_never_oversold` holds. Run 20 times
- [ ] The old `{shopId, address}` shape still works, and all existing order tests pass unchanged
- [ ] With `FOR UPDATE` removed from `stock.lock` the last-pack test fails

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_checkout.py tests/test_orders.py tests/test_pay.py`

### Task 6: 🔒 Paying, the hold, cancelling an unpaid order

**Blocked by:** Task 5

**Labels:** type:feature, security

**Goal:** a payment never pays for goods that someone else holds, and an unpaid order can be dropped with no money moved.

**Files:**

- Create: `backend/tests/test_hold.py`
- Modify: `backend/app/order_actions.py`, `backend/app/routers/orders.py`, `backend/tests/test_mono.py`, `backend/tests/test_pay.py`, `backend/tests/test_me.py`, `src/api/schema.d.ts`

**Steps:**

- [ ] Failing tests first.
- [ ] `order_actions.rearm(db, user, order_id)`: its own short transaction. `own(lock=True)` → its lines’ shelf rows `stock.lock` → `now = clock.now()`. Only for an `unpaid` order with lines; anything else returns and lets the payment answer as today. Hold alive: `held_until = now + HOLD`. Hold over: count with `exclude_order` = this order; not enough → `409 out_of_stock` with the order’s lines, the order stays unpaid; enough → `held_until = now + HOLD`. Commit.
- [ ] `pay()` and `pay_mono()` call `rearm` after `limits.hit` and before the payment’s own `own(lock=True)`. `pay_mono` on an already `pending` order does not re-arm (it holds while the invoice is open). The mono call stays outside any shelf lock.
- [ ] `order_actions.cancel_unpaid(db, user, order_id) -> Order`: `own(lock=True)`; `pending` → `409` “This order is being paid”; `cancelled` and never paid (`paid_at` is null) → the order as it is; `unpaid` → `cancelled`. No payment row, no refund, no shelf lock. Orders from before M6b work the same.
- [ ] `POST /api/orders/{id}/cancel` reads the order without a lock and sends a never-paid order to `cancel_unpaid`, a paid one to `cancel` as today. `order_actions.cancel` itself does not change, so the M6 agent still cancels paid orders only.
- [ ] `POST /api/orders/{id}/back-to-cart`: `cart.lock` → `own(lock=True)` → must be `unpaid` → `cancelled` → the cart becomes the order’s lines that are still available, each at `min(quantity, available, 10)`; lines with nothing left are dropped. Answers the cart.

**Acceptance criteria:**

- [ ] A payment that starts just before `held_until` and another user’s checkout of the same last pack just after it: never two holding orders on that pack. Run 20 times
- [ ] After 15 minutes of the test clock another user can check out the goods; the first user’s payment is then `409 out_of_stock`, or goes through when the goods are still there
- [ ] A `pending` mono order holds past `held_until`; a `failure` or `expired` webhook gives the goods back
- [ ] A cancel before takeoff gives the goods back and refunds the full total, goods included
- [ ] Cancelling an unpaid order: another user can check out its goods at once; no payment or refund row appears; a second press answers the same order; a `pending` order is refused
- [ ] Back to the cart: one cancelled order and a cart with the lines that are still available
- [ ] Deleting an account with an unpaid order frees its goods
- [ ] The existing cancel, pay and mono tests pass unchanged

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_hold.py tests/test_mono.py tests/test_pay.py tests/test_me.py`

### Task 7: 🔒 Demo guests: seeded lines and “another buyer”

**Blocked by:** Task 5

**Labels:** type:feature, security

**Goal:** a guest’s history has goods, and the guest can see the refusal live.

**Files:**

- Modify: `backend/app/seed.py`, `backend/app/seed_data.py`, `backend/app/routers/cart.py`, `backend/tests/test_demo.py`, `backend/tests/test_cart.py`, `src/api/schema.d.ts`

**Steps:**

- [ ] Failing tests first.
- [ ] `fill_demo`: every seeded order gets 1–3 lines from its shop (guests on their own shelves, Julia on the shared ones), `goods_total` and payment amounts that match `total_usd`. The order awaiting payment gets `held_until = created_at + HOLD`, so it shows “Reservation expired” and Pay re-arms it.
- [ ] `POST /api/cart/another-buyer`: not a demo account → `403` code `demo_only`, as the breakdown endpoint. `cart.lock` → the cart’s first line (by line id) → `stock.lock` of that one row → `now` → set `quantity` so that this line is short by one: `available = max(0, line quantity − 1)`, never below what holding orders already have. Empty cart: `409`. Answers the cart.

**Acceptance criteria:**

- [ ] A guest’s checkouts change neither another guest’s shelves nor the shared ones
- [ ] “Another buyer” as a registered user: `403 demo_only`; as a guest the next checkout is `409 out_of_stock` for that line
- [ ] “Another buyer” on a line already short changes nothing that is held; the stock never goes negative
- [ ] A new guest’s seeded orders all have lines, and their payments equal `total_usd`

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_demo.py tests/test_cart.py`

### Task 8: Screens: catalog, product, cart

**Blocked by:** Task 1, Task 2, Task 4

**Labels:** type:feature

**Goal:** a user can find a product, choose its variant and shop, and fill the cart.

**Files:**

- Create: `src/api/catalog.ts`, `src/api/cart.ts`, `src/components/CatalogPage/` (`CatalogPage.tsx`, its CSS module), `src/components/ProductPage/`, `src/components/CartPage/`, `src/app/(app)/catalog/page.tsx`, `src/app/(app)/catalog/[id]/page.tsx`, `src/app/(app)/cart/page.tsx`, `tests/e2e/catalog.spec.ts`
- Modify: `src/api/index.ts`, `src/api/types.ts`, `src/api/errors.ts` (keep `lines` of a `409`)

**Steps:**

- [ ] Failing e2e tests first.
- [ ] Follow the approved mockups. Images through `next/image` from `/products/`.
- [ ] Catalog: search (debounced, on the server), category chips, cards; the cart entry with its count from `GET /api/cart`.
- [ ] Product: option chips pick the variant; the offers of that variant; stepper 1–10; “Add to cart”. `cart_other_shop` opens `ConfirmDialog` “Replace the cart from <shop>?”, which repeats the call with `replace`.
- [ ] Cart: lines with steppers and remove, “only 2 left” / “Out of stock”, the goods total, `EmptyState` when empty. No Checkout button yet (Task 9).
- [ ] Nothing links to these routes yet; e2e opens `/catalog` directly.

**Acceptance criteria:**

- [ ] e2e: search “paracetamol” → product → three pharmacies with prices and “4 left” → add → the cart shows it with the count on the entry
- [ ] e2e: a product of another shop asks to replace the cart; Replace leaves only the new line
- [ ] e2e: a variant with fewer left than the line shows the warning
- [ ] Screenshots in both themes match the mockups

**How to verify:** `npm run lint && npm run build && npm run test:e2e -- tests/e2e/catalog.spec.ts`

### Task 9: Screens: checkout, refusal, the switch

**Blocked by:** Task 1, Task 6, Task 7, Task 8

**Labels:** type:feature

**Goal:** the new flow replaces the old one: catalog → cart → checkout → pay.

**Files:**

- Create: `src/components/CheckoutPage/` (from `OrderDeliveryPage` steps 2–3), `src/app/(app)/checkout/page.tsx`, `tests/e2e/checkout.spec.ts`
- Modify: `src/components/CartPage/`, `src/app/(app)/order/page.tsx` (a redirect to `/catalog`), `src/app/(app)/home/page.tsx`, `src/api/delivery.ts`, `src/api/orders.ts` (`quote()` and `uahTotal()` add `goods`), `src/components/PaymentSheet/PaymentSheet.tsx`, `tests/e2e/order-delivery.spec.ts`, `tests/e2e/journey.spec.ts`, `tests/e2e/screens.spec.ts` and any other spec that walks the shop step
- Delete: `src/components/OrderDeliveryPage/` once nothing imports it

**Steps:**

- [ ] Failing e2e tests first.
- [ ] Cart: “Checkout”, disabled while `fits` is false; the demo action “Simulate: another buyer takes the last ones”, for demo accounts only (`getMe().isDemo`), in the cart and on checkout step 3 (`docs/design/m6b/`).
- [ ] Checkout: `AddressField`, then goods + delivery + taxes + total from the cart quote, the takeoff estimate (`WaitingLine`), Confirm with one idempotency key per checkout as today. `409 out_of_stock` shows the refusal state; “Set to 2” and “Remove” change the cart and stay on step 3: the refusal goes when every line fits and the totals follow (mockup states 36–38).
- [ ] Payment sheet: a goods line in the totals; “Pay $X” and ₴ include goods (the client total must equal `payments.total_usd`). A `409 out_of_stock` at payment shows its message (the full state comes in Task 10).
- [ ] Home: the new-order link goes to `/catalog`; `/order` redirects there.

**Acceptance criteria:**

- [ ] e2e at 375 px: search → product → cart → checkout → pay with the demo card → the live map
- [ ] e2e, demo account: “another buyer” → Confirm is refused naming the line → Set to the available number → Confirm → pay
- [ ] e2e: the payment sheet’s total equals the order’s `total_usd` with a promo applied
- [ ] Every e2e spec passes in CI
- [ ] Screenshots in both themes match the mockups

**How to verify:** `npm run lint && npm run build && npm run test:e2e -- tests/e2e/checkout.spec.ts tests/e2e/order-delivery.spec.ts tests/e2e/journey.spec.ts`

### Task 10: Screens: order lines, hold, cancel, back to the cart

**Blocked by:** Task 1, Task 9

**Labels:** type:feature

**Goal:** an unpaid order shows its goods and its hold, and can be cancelled or turned back into a cart.

**Files:**

- Modify: `src/components/PaymentSheet/PaymentSheet.tsx` and its CSS module, `src/app/(app)/home/page.tsx`, `src/components/ParcelCard/ParcelCard.tsx` (only if `note` is not enough), `src/api/orders.ts`, `src/api/index.ts`, `tests/e2e/payments.spec.ts`, `tests/e2e/home.spec.ts`

**Steps:**

- [ ] Failing e2e tests first.
- [ ] Payment sheet: the lines (product, variant, quantity, price). In the hold’s last 5 minutes “Reserved for 4 min”, after it “Reservation expired” (Pay still works: the server re-arms).
- [ ] Home card of an unpaid order: the same note through `ParcelCard`’s `note`.
- [ ] “Cancel order” on an unpaid order with `ConfirmDialog`; after it “Order cancelled. You were not charged”. A `pending` order shows the server’s “This order is being paid”.
- [ ] `409 out_of_stock` at payment: the lines that failed and “Back to the cart”, which calls `back-to-cart` and opens `/cart`.
- [ ] Orders from before M6b (no lines) look as today.

**Acceptance criteria:**

- [ ] e2e: cancel an unpaid order; it leaves “Expecting payment” and the transactions show nothing new
- [ ] e2e: an order whose goods were taken meanwhile → Pay is refused → Back to the cart → the cart has the available lines and the order is cancelled
- [ ] e2e: with the hold set into its last minutes the time left shows; past it “Reservation expired”
- [ ] Screenshots in both themes match the mockups

**How to verify:** `npm run lint && npm run build && npm run test:e2e -- tests/e2e/payments.spec.ts tests/e2e/home.spec.ts`

### Task 11: Remove the delivery-only checkout

**Blocked by:** Task 9

**Labels:** type:chore

**Goal:** an order is only ever created from the cart.

Start only when the coordinator has seen Task 9 live on Vercel, so the frontend in production no longer sends `shopId`.

**Files:**

- Modify: `backend/app/routers/orders.py`, `backend/tests/helpers.py`, the backend tests that post `{shopId, address}` (`test_orders.py`, `test_fleet.py`, `test_flight.py`, `test_me.py`, `test_order_status.py`, `test_tracking.py`, `test_assistant_actions.py`, `test_pay.py`), `tests/helpers.ts`, `src/api/schema.d.ts`

**Steps:**

- [ ] `POST /api/orders` takes `{address}` only. A body with `shopId` gets `422`. `POST /api/orders/quote` keeps `{shopId, address}` for the address change.
- [ ] One backend helper `new_order(client, shop=…, lines=…)` fills a cart and checks out; the tests use it. The same for `newOrder` in `tests/helpers.ts`.
- [ ] Remove the delivery-only branch and the old `replay` comparison by shop.

**Acceptance criteria:**

- [ ] No code path creates an order without going through `checkout`
- [ ] The address change still quotes and saves as before
- [ ] The whole backend suite and the e2e suite in CI pass

**How to verify:** `cd backend && ~/.local/bin/uv run pytest`, and a green CI run.

### Task 12: 🔒 Assistant: catalog tools and `add_to_cart`

**Blocked by:** Task 4, #231, #232

**Labels:** type:feature, security

**Goal:** the assistant answers from real stock and can put a product in the cart only through the button.

**Files:**

- Modify: `backend/app/assistant.py`, `backend/app/assistant_tools.py`, `backend/app/assistant_actions.py`, `backend/app/assistant_fake.py`, `backend/app/routers/assistant.py`, `backend/app/models.py`, `backend/tests/test_assistant_tools.py`, `backend/tests/test_assistant_agent.py`, `backend/tests/test_assistant_actions.py`, `backend/tests/test_assistant_api.py`, `src/api/schema.d.ts`
- Create: the next Alembic migration

**Steps:**

- [ ] Failing tests first. Read the merged M6.6 code first: the shapes of `propose`, the `confirm` event and the card come from there.
- [ ] Migration: `assistant_actions.kind` allows `add_to_cart`; `assistant_messages.button` allows `cart`.
- [ ] `find_products(query)`: `catalog.search` with limit 5, then per product its variants and per shop the price and what is available on the user’s shelves. Shop names and their addresses are public; no order address is ever returned.
- [ ] `get_cart()`: `cart` as `GET /api/cart` gives it.
- [ ] `propose_add_to_cart(product, variant, shop, quantity)`: the variant must be one `find_products` returned in this turn (as `seen_orders` does for orders); otherwise the tool tells the model to ask for the size or the color. The card is built by the server: product, variant, shop, price, quantity, “Not reserved until checkout”, and “Replaces your cart from <shop>” when it does. Payload: `{stock, quantity, replace}`.
- [ ] `_execute` for `add_to_cart`: one transaction, `cart.add(…, replace=payload.replace)`, which checks everything again. The result line says what is in the cart now.
- [ ] `Reply.button` gets `cart` (“Open cart”, no order id). `_status` gets “Searching products…” and “Checking your cart…”, never the model’s text.
- [ ] Prompt: asked to buy, check out or pay, the assistant says that checkout and payment are done on the cart screen. No tool creates an order or pays.
- [ ] `assistant_fake.py`: by keyword, “paracetamol” → `find_products` → an answer listing the shops; “add” → `propose_add_to_cart` of the first offer → “Press the button on the card”.

**Acceptance criteria:**

- [ ] Three parallel presses of the `add_to_cart` button add the product once. Run 20 times
- [ ] An invented variant or a variant not returned in this turn: no action is stored
- [ ] A card for another shop says it replaces the cart; confirming it leaves only that line
- [ ] “Buy it and pay” with the scripted model: no order and no payment appear, and the answer points to the cart
- [ ] No tool result sent to the model contains a stored address (the M5/M6 test covers the new tools)
- [ ] The M6 actions and their tests pass unchanged

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_assistant_tools.py tests/test_assistant_agent.py tests/test_assistant_actions.py tests/test_assistant_api.py`

### Task 13: Delivery rules for goods

**Blocked by:** Task 6, Task 12

**Labels:** type:feature, documentation

**Goal:** the assistant’s rules search knows how goods, the hold and cancelling work.

**Files:**

- Modify: `backend/app/rules/delivery-rules.md`, `backend/tests/test_rules_text.py`

**Steps:**

- [ ] New `##` sections, each about 150 words at most and readable alone: goods and prices (prices include tax, one shop per order), the 15-minute hold, out of stock at checkout and at payment, cancelling an unpaid order (no charge) and what a cancel gives back.
- [ ] Update “Cancelling and refunds” (the refund includes the goods) and “What the assistant can and cannot do” (searches products, adds to the cart with a button, never checks out or pays).
- [ ] The test compares the numbers with the constants: `stock.HOLD`, the 1–10 quantity, the 20 lines.
- [ ] `python -m app.rules` locally; production re-embeds the changed sections at start (`start-prod.sh`).

**Acceptance criteria:**

- [ ] Changing `HOLD` without the text makes the test fail
- [ ] `test_rules_search.py` still passes
- [ ] The review compared each new rule with the code and lists the places in the PR

**How to verify:** `cd backend && ~/.local/bin/uv run pytest tests/test_rules_text.py tests/test_rules_search.py`

### Task 14: Chat screen: `add_to_cart` card, Open cart

**Blocked by:** Task 1, Task 9, Task 12, #232

**Labels:** type:feature

**Goal:** the user sees what goes into the cart, confirms it, and can open the cart from the chat.

**Files:**

- Modify: `src/components/ActionCard/` (from M6.7), `src/components/AssistantPage/AssistantPage.tsx`, `src/api/assistant.ts`, `tests/e2e/assistant.spec.ts`

**Steps:**

- [ ] Failing e2e tests first, with the scripted model.
- [ ] The `add_to_cart` card in `ActionCard`, from the approved mockup. After the result, `invalidate()` so the cart count updates.
- [ ] “Open cart” under an answer with `button: cart` links to `/cart`.

**Acceptance criteria:**

- [ ] e2e: “Is there paracetamol nearby?” → shops listed → “Add one pack from the first one” → card → Confirm → the cart has it
- [ ] e2e: a fast double click adds once
- [ ] Screenshots in both themes match the mockups

**How to verify:** `npm run lint && npm run build && npm run test:e2e -- tests/e2e/assistant.spec.ts`

### Task 15: 🔒 Deployment, production check, documents

**Blocked by:** Task 10, Task 11, Task 13, Task 14, #234

**Labels:** type:rollout, owner, security

**Goal:** the catalog and the stock work in production, and the decisions and their limits are written down.

**Files:**

- Create: `docs/adr/<next free number>-stock-computed-from-orders.md` (0006 if M6.9 took 0005), `docs/handover/m6b.md`
- Modify: `docs/security/threat-model.md`, `docs/spec/roadmap.md`, `docs/deploy.md`, `README.md`, `CLAUDE.md`

**Steps:**

- [ ] After the deploy, `prod-check`. Check in the Render log that `seed --catalog` seeded the products and shelves and took a normal time.
- [ ] Production, in a new demo account: search paracetamol, add, “another buyer”, the refusal, fix, pay with mono’s test card, the map; cancel an unpaid order; the chat card. In a registered test account: one checkout and a cancel before takeoff with its refund.
- [ ] Threat model: the new lock level (shelf rows by id, between the order and the fleet; the cart lock on the user row), the checkout limit and why (one account could keep the shared shelves held), the known limit that a pending order holds while mono cannot be reached, demo guests’ own shelves and `demo_only`.
- [ ] ADR: stock computed from orders, compared with a counter on the shelf and with optimistic versions; what is lost (a sum over order lines at every check, growing with history) and when to change it.
- [ ] Handover, the roadmap row (plan and handover links, ✅), `CLAUDE.md` structure lines (`stock.py`, `catalog.py`, `cart.py`, `routers/catalog.py`, `routers/cart.py`, the handover pointer).

**Acceptance criteria:**

- [ ] The production check is written down step by step, with what did not work
- [ ] The ADR names the three approaches and the reason for the choice
- [ ] The threat model’s lock order has one rule for every path, the shelf rows included
- [ ] No key and no personal data in the logs of that check

**How to verify:** read the handover next to the Render logs.

## Not in this milestone

Do not create issues for these.

- A shop screen, filters other than the category, sorting, favourites, a shopping list.
- Prescription medicines, instructions, analogues, medical advice.
- A weight or size limit of a parcel; several shops in one order.
- Partial cancel or refund; changing the goods of an order after checkout.
- An admin screen for stock.
- Checkout or payment by the assistant; cancelling an unpaid order from the chat; new MCP tools.
- Full-text or vector search of products.
