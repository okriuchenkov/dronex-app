# ADR 0006: stock computed from orders under shelf-row locks, not a counter on the shelf and not optimistic versions

Date: 2026-12-19. Status: accepted.

## Context

M6b adds goods to orders ([spec](../spec/2026-12-19-m6b-catalog-cart-design.md),
[plan](../plans/2026-12-19-m6b-catalog-cart.md)). A shelf row (`stock`) is one shop's offer of one variant: a price and
a quantity. Registered users share one set of shelves; each "Try demo" account has its own. The owner's rules: goods
are taken at checkout, an unpaid order holds them for 15 minutes, a pending mono invoice holds them while it is open, a
paid order holds them for good, and a cancel or an expired hold gives them back with no extra step. Of two buyers of
the last pack exactly one gets it. Constraints: everything stays free, one Render instance with no background worker
and no cron, PostgreSQL 17, and the project already runs on row locks with a written lock order
([threat model](../security/threat-model.md)).

## Decision

- **Nothing stores what is free.** `stock.quantity` is what the shop has had in total. A shelf row's available stock is
  `quantity − Σ quantity of the lines of holding orders` (`stock.available`). An order holds its goods when it is
  `paid` or `pending`, or `unpaid` with `now < held_until` (`stock.holding`, the one place the rule is written).
- **Taking or prolonging locks; giving back does not.** Checkout (`order_actions.checkout`), the re-arm at the start of
  every payment of an order that is not yet `pending` (`order_actions.rearm`) and the demo "another buyer" lock the shelf rows they touch in id order
  (`stock.lock`: `ORDER BY id FOR UPDATE`), then read the clock, then count in a separate statement. A cancel, an
  expired hold and a failed or expired mono invoice only change a status or let a time pass: no shelf lock, no release
  step that could run twice or never.
- **Restocking is the seed.** Delivered orders keep counting (those goods are gone), and `seed --catalog`, which runs at
  every production start, raises each shared row to its base level plus what holding orders take
  (`GREATEST(quantity, base + held)`): it never lowers a quantity, so it can never oversell.

## The three approaches

1. **Computed from orders (chosen).** As above. It is how the drone fleet already works (ADR 0004: a drone's busy time
   is read from its paid orders). There is one source of truth, the order and its lines, and an order that stops
   holding gives its goods back by that fact alone.
2. **A counter on the shelf row.** Checkout runs `quantity = quantity − n WHERE quantity >= n`, a cancel or expiry
   `+ n`. Reads are cheaper, but every way of giving back must write: a cancel, a failed and an expired invoice, a
   refund, an account deletion, and an expired hold, which has no request of its own. Without a worker the release
   would have to run on whatever request passes by, and each release needs a guard against running twice. More
   states and more places to be wrong, and a missed release keeps a pack away for good.
3. **Optimistic versions on the shelf row.** Read the rows and their versions, write the order, and fail if any version
   moved, then retry. A cart of several lines retries as a whole on any change to any of its rows, so a busy row
   (the showcase pharmacy pack) starves the others; and it would be the one place in the project that does not use row
   locks and the written lock order.

**Why 1:** it is the only one where giving back cannot go wrong, because nothing has to happen. The cost is on the read
side, and at this size the read is cheap. The oversell question becomes one lock rule (lock, then read the clock, then
count), which the parallel tests check directly (`test_checkout.py::test_last_pack_goes_to_one_buyer`,
`test_five_buyers_three_packs`, `test_opposite_order_carts_do_not_deadlock`; `test_hold.py::test_payment_at_the_edge_of_the_hold_and_a_checkout`).

## What is lost

- **A sum over order lines at every check, growing with history.** `stock.available` sums the lines of every holding
  order on the asked rows. Paid orders hold for good, so a row's sum covers every paid line ever sold from it. What
  bounds it today, from the code: one query per check for at most 20 rows (`cart.MAX_LINES`), through the index
  `ix_order_items_stock_id` (migration `0018`) and the orders' primary key; a demo guest's shelves and orders are
  deleted with the account after a day (`cleanup.py`), so their history is one day of one visitor; the shared shelves
  grow only with registered users' paid orders, which the checkout limit (`CHECKOUT`, 20 an hour per user) and the
  payment limits (`DEMO_CARD`, `MONO_INVOICE`, 10 an hour per user each) keep small. Cancelled and expired orders' lines
  are still read through the index and then dropped by `holding`.
- **`quantity` only grows.** It means "delivered to the shop in total", not a number a person would type; the seed's
  top-up is the restock.
- **A screen's count can be stale either way.** The cart (`cart.get`) and the catalog (`catalog.product`) read
  `stock.available` without a lock, so right after another user's checkout commits a screen can show more than is
  left, and right after a hold ends, less. That is why `checkout` counts again under the shelf locks and refuses what
  no longer fits.

## When to change it

- When the sum shows up in checkout or payment time, or a shared row reaches tens of thousands of lines: keep the
  computed rule for live holds and fold finished orders (delivered or cancelled) into a per-row `sold` number written
  once when an order finishes, so the sum covers only unfinished orders.
- When shelves get a real stock source (an admin screen or a shop feed): that writes `quantity`, and the rule stays.
- If the project moves to a service with a worker, the counter (approach 2) becomes possible, but the release step and
  its guard would still be new code to get right.

## Consequences

- One more level in the global lock order: the `users` row → the order → shelf rows in id order → the fleet. The cart
  lock is the user row (`FOR NO KEY UPDATE`). The threat model lists every path that takes locks
  ([section "Catalog, cart and stock (M6b)"](../security/threat-model.md#catalog-cart-and-stock-m6b)).
- Every payment (except a mono Pay on an order that is already `pending`, which returns the open invoice) starts with a re-arm in its own short transaction (it commits before the payment takes the order's
  lock and the fleet), so no network call to mono is made while shelf rows are locked
  (`test_mono.py::test_no_shelf_lock_while_mono_creates_the_invoice`).
- A pending order holds its goods for as long as its mono invoice is open, with no time bound of its own; if mono
  cannot be reached, the goods stay held until it can (`test_mono.py::test_pending_order_holds_past_held_until_and_a_closed_invoice_gives_back`).
- Load-test numbers for "pay" are not comparable with those before M6b: a payment now locks shelf rows
  ([handover M6b](../handover/m6b.md)).
