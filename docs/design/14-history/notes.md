# M1.12 Delivery history and empty states: notes (iteration 2)

File: `index.html` (390 px frames, dark and light theme, no external resources).

## What changed in this iteration
- **Grouping by month** (owner's decision): a "June 2023" heading (Kallisto 18 px) above a group of cards. The heading is not sticky (it can be made sticky during development).
- **Load more**: a button at the bottom (ghost, 52 px); loading (disabled, spinner + "Loading…", `aria-busy`, no animation under reduced-motion); end of list ("All deliveries loaded", no button); load error (inline "Couldn’t load more deliveries." + a 44 px "Try again", already loaded items stay); focus on the button (3 px outline in the text color).
- **Search still works**, and results are also grouped by month (3 results, 1 result); "Nothing found" is unchanged.
- The loading skeleton includes the month heading.
- **Tokens**: all custom values removed; colors are 1:1 from `src/app/tokens.css` (main): `--color-text-secondary` #a9a9a9 / #595959, `--color-link` #ff6b6d / #ba1b1d, `--color-border` #404040 / #dddddd, `--color-success` #008000 (task #34 will change the dark one to #3FB950; success is not used on these screens). Only layout aliases remain (`--page`, `--card`, `--skel` refer to tokens). The `--chip` and the Inter font from Google Fonts are removed (no external resources; the fallback font is the system sans-serif). The always-dark home header keeps the literal #A9A9A9 (= the dark token value).
- A consequence of the tokens: `--color-border` in the dark theme (#404040) almost blends into the #101010 background, so the border of ghost buttons ("Load more", "Clear search") is `--color-text-secondary`; the disabled state uses `--color-border`.
- The button focus ring uses the text color from the token (no custom rgba).

## Decisions (earlier, still valid)
- The header is like Notifications, the cards are like the home screen (📄 → `/track/<id>` at the Delivered stage). List: `--color-bg` background, `--color-surface` card; the home screen is as in `10-home-*`.
- Empty states of the home screen are compact hint cards; "Show all" is hidden when the history is empty.
- Contrast: #a9a9a9 on `--color-surface` (#323334) ≈ 5.4:1. On the home screen in the dark theme the date sits on `--color-surface-2` (#404040) ≈ 4.4:1, slightly below 4.5; proposal: accept the deviation or lighten the date on these cards.

## Components
Reuse: OrderCard, SearchField, the screen header, icons `public/*.svg`. Add: `MonthGroup` (heading + list), `LoadMoreButton` (idle/loading/focus), `InlineError` (text + Try again), `EmptyState`, `OrderCardSkeleton`.

## Open questions for the owner
1. Does search cover the whole history (on the server) or only what is loaded? The mockup shows the full result without Load more.
2. Page size for loading more (the mockup has ~8–10 cards) and the month order (currently newest on top).
3. Is a sticky month heading needed while scrolling?
