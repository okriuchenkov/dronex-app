# M2.13 Order delivery: mockups (#60)

`index.html` has 17 blocks, each in dark and light theme, 390 px frame. Only tokens from `docs/design/README.md`,
icons from `public/`, the Kallisto font; no external resources. The header is always dark (as in M1).

## What is drawn
1. **Home**: a red "Order delivery" button (drone icon) under the search row in the dark header; with orders; a new
   user (the "No deliveries yet" stub); button states: default / pressed / focus.
2. **Store selection** (step 1 of 3): 6 partners (category icon, name, "category · address"); loading (skeletons);
   the "Couldn't load stores" error + Try again; row states (pressed, focus, long values).
3. **Address** (step 2): the selected store with "Change"; an empty field with focus; suggestions ("worth", match in bold, one row pressed);
   "No addresses found"; `We don't deliver there yet` under the field (`link` border); a search error + Try again; field states.
4. **Summary** (step 3): store, address (both with "Change"), Delivery / Taxes / Total, ETA, Confirm; loading (Confirm inactive,
   "Calculating price…"); a calculation error; a long address, a large amount, Confirm in progress.

The numbers in the example are computed per the spec: 2.4 km → $5 + 2×2.4 = $9.80, tax 8.875 % = $0.87, total $10.67; flight 2.4/40 h + 2 min ≈ 6 min.

## Decisions
- Picking a suggestion goes straight to the summary (no "Continue" button): fewer steps, as in plan Task 14. The "out of zone" error is shown at the field, and the field keeps the entered text.
- The suggestions are the same for Mapbox and for the fallback list from the server: the user sees no difference.
- Errors are a block with a `link` left stripe and "Try again" (as in earlier mockups), not an empty list.
- The inactive Confirm is gray (`card` background + `text-secondary`), as the owner decided for inactive buttons.
- All tap targets ≥ 44 px, secondary text `text-secondary` ≥ 4.5:1 on a card in both themes.

## Components
Reuse: `AppHeader` (dark header; the steps need a "back + title" variant), `Button`, `TextField`, `Section`,
`Spinner`, `EmptyState`, the `ParcelCard` style (category disc), icons `public/*_icon.svg`, `search_icon.svg`, `arrow_back.svg`, `icons/drone.svg`, `icons/pin.svg`.
Add: `ShopRow`, `AddressField` + the suggestions list, `PriceRows`, an error block with "Try again" (if there is none yet).

## Owner's decisions (2026-12-15)
- The "Order delivery" button goes in the header under the search.
- The bell counter is hidden when there are no notifications (new user).
- The zone error gets a hint "Choose an address south of Houston St" (secondary text).
- ETA is "About 6 min" / "About 1 h 12 min".
- The store addresses are fictional, Lower Manhattan.
- Address suggestions are only inside the zone (in the example, "worth" has no addresses outside the zone).
