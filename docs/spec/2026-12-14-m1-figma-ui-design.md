# M1: Dronex interface from Figma

Status: approved by the owner 2026-12-14. Roadmap: [roadmap.md](roadmap.md).

## Why

Dronex is a portfolio project (see the roadmap). M1 provides the foundation on which the backend, real-time and AI are built in M2+:
the whole interface from Figma, clickable as designed, in dark and light themes, on mocks. Right after M1 there is a demo
that is worth showing, and the mocks are structured so that in M2 a real API replaces them without reworking the screens.

## Goals

- All screens from `docs/design/screens/*.png` are implemented to the mockup, mobile layout (mockup 390 pt; correct at 375–430 px).
- Every screen is in the dark and light theme. Where there is no light mockup (tracking, notifications, promo), it is built from the tokens.
- All transitions from the navigation map below work.
- Data goes through `src/api/`: asynchronous typed functions shaped like the future FastAPI REST API.
- A live Mapbox map with an animated drone flight along the route and changing delivery stages.
- Missing screens are drawn by design-agent and approved by the owner before layout.
- e2e (Playwright) covers the main scenarios in both themes; GitHub Actions runs lint, build, e2e on every PR.

## Non-goals (M1)

Backend and database; real authentication; real payments and Stripe; interface translation (i18n);
Face ID and the Top-up screen; the "Cancel" swipe on a parcel; store catalog, checkout, AI chat (these are M2/M5);
desktop layout; React Native; offline/PWA.

## Anti-goals (failure, even if it "works")

- Reworking what is already drawn in Figma without the owner's consent.
- Colors and fonts outside the tokens; a screen that looks good in only one theme.
- Storing a full card number or CVV anywhere (state, localStorage, logs).
- Secrets in the repository (including the Mapbox token): only `.env.local`, and `.env.example` in the repo.
- Screens that fetch data bypassing `src/api/` (M2 would then turn into a rewrite).
- Parallel dev agents editing the same shared files.

## Constraints

- Stack from ADR 0001: Next 16 App Router, React 19, TypeScript, CSS Modules (no CSS-in-JS or Tailwind).
- Accessibility: interactive elements are `<button>`/`<a>`, not `div` with `onClick`; tap targets ≥ 44×44; visible focus;
  text contrast ≥ 4.5:1; icon buttons have `aria-label`.
- The "Facebook / Google" buttons on the sign-in screen are visual only, with no OAuth.
- Task process: `docs/process/task-workflow.md`: up to 3 dev agents in parallel in separate worktrees.

## Approaches (considered)

- **A. Screen by screen**: each task lays out one whole screen, shared parts are extracted along the way.
  Fast first result, but parallel agents conflict on shared components and tokens, and the look drifts apart.
- **B. Foundation first, then screens in parallel**: ✅ **chosen by the owner.** Three sequential foundation tasks
  (tokens and themes, shared components, data layer), then screens in parallel, with design-agent drawing the missing ones at the same time.
  Agents do not overlap, the look is consistent, M2 touches only `src/api/`. The cost is that the first "final" screen comes a bit later.
- **C. Rewrite from scratch**: rejected: B replaces the old components anyway, but keeps the routes and e2e.

## What is decided

### Navigation

```
/  onboarding (Get started → /sign; Sign up → /register)
/sign ↔ /register ↔ /restore            sign-in/registration/recovery
/language                               language selection (only from Settings)
/home                                   home
   🔔 → /notifications                  ☰ → menu (overlay)
   search by tracking number (filters all sections)
   $ on "Expecting payment" → payment sheet → the order moves to "Current activity"
   ↗ on "Current activity" → /track/[orderId]
   📄 on "Tracking history" → /track/[orderId] (completed route)
   Show all → /history                  (new screen)
menu: avatar/name/city, Dark theme switch, Home page, Support, Settings, Rate Us, Log out
   Support → /support (stub for the future AI chat, new screen)
   Settings → /settings (language, theme; new screen)
   Rate Us → modal with stars (new screen); the rating is only saved locally
   Log out → /sign
bottom bar (on home, promo, profile): Home · Promo · Profile (icons: house, ticket, person, per `10-home-tabbar`)
/promo → tap on a promo → payment sheet with the discount applied (51-promo-payment)
/profile → Edit (/profile/edit), Credit cards → Edit (/profile/cards), Add credit card (/profile/cards/new)
```

Old addresses are not kept: `/user` → `/profile`, `/track` → `/track/[orderId]`; e2e is updated in the same task
that changes the route. Onboarding is the same for both themes (it is a photo, there is no light mockup).

### Behavior

- **Sign-in is simulated.** Any non-empty e-mail and password let you in; the session is a flag in `localStorage`. Without a session,
  protected screens (`/home` and everything after sign-in) redirect to `/sign`. Log out clears the session.
- **Theme.** `data-theme` on `<html>`, system by default (`prefers-color-scheme`), the user's choice
  in `localStorage`. No flash of the wrong theme on load.
- **Language.** The selection screen works and remembers the choice; the interface stays in English.
- **Home.** There is no "Cancel" (swipe) button: the parcel card has none. If a section is empty (for example, all orders
  are paid), an empty state from design-agent is shown.
- **Payment (mock).** A sheet as in the mockup: default card (last 4 digits), CVV field, promo code, amount, taxes,
  "Pay $X". Pressing it gives a short loading, success, and the order moves from "Expecting payment" to "Current activity".
  CVV is not saved and is not passed on beyond the mock function.
- **Cards (mock).** List and editing as in the mockup. Adding is the form from the mockup (Name, Card number, MM/YY, CVV),
  with validation (length, Luhn, expiry); only brand, last 4 digits, name and expiry are saved. In M4 the form will be replaced by Stripe.
- **Profile.** Edits to name and e-mail are saved in the mock state.
- **Notifications, promo, history**: lists from the mocks, as in the mockups.

### Tracking

- Mapbox GL JS with the standard `dark-v11` / `light-v11` styles (we do not make a custom style in Mapbox Studio).
- The route (red line) is a polyline hard-coded in the fixtures along the streets of Lower Manhattan from the warehouse to
  "34 Worth St." (the implementer picks the coordinates); the drone moves along it with animation.
- An "Estimated time" sheet at the bottom; expanded (`21-tracking-steps`), it shows the stages Accepted → Sent → Arriving → Delivered
  with times. The stage and ETA change as the simulation progresses.
- The simulation runs on the client from `src/api/` (a subscription function that emits coordinates and status on a timer),
  exactly the shape that a WebSocket from the backend will replace in M4.
- The token is `NEXT_PUBLIC_MAPBOX_TOKEN` in `.env.local` (a public Mapbox token, restricted by URL);
  `.env.example` is in the repository. Without a token, a neat placeholder is shown instead of the map and the rest of the screen works
  (so e2e and CI do not depend on Mapbox). Creating a Mapbox account and token is the owner's task (label `owner`).

### Data layer `src/api/`

- Asynchronous typed functions mirroring the future endpoints: orders (list by status, single order, payment),
  tracking (position subscription), promo, notifications, profile (`me`, update), cards (list, add, delete),
  auth (login/register/restore, mocks).
- The data is fixtures from the mockups: Julia Mayer, New York City; parcels American Eagle / DXL / Colson Patisserie /
  Pet Supplies Plus / Meds Pharmacy / Samsung Service Center with the tracking numbers from the mockups; cards Visa …0055 and …8668;
  promos Amazon −20%, DXL −5%, Samsung −20%; address "New York, 34, Worth St.", ETA 5:55 PM.
- Changes (payment, profile, cards) live in shared in-memory state and are visible on all screens; after a page
  reload the mocks reset (except session, theme and language).

### Visuals

- Tokens are CSS variables for both themes. The table in `docs/design/README.md` is preliminary: the "Foundation 1" task
  samples exact colors from the mockup PNGs (both themes), updates the table and attaches to the PR a screenshot of the tokens page;
  the owner sees and approves the set at merge, before screens start.
  Hard-coding colors in components is forbidden (except in the tokens themselves).
- Fonts: headings are Kallisto (`next/font/local`), body text is **Inter** (`next/font/google`, with Cyrillic) as a
  free replacement for Forma DJR Micro from the mockup (owner's decision). The body font is set by a single CSS variable.
- Icons are the existing `public/*.svg`; missing ones (bottom bar, delivery stages, notifications, promo) are SVGs from the
  mockup or as close as possible.

### New screens (design-agent, before layout, approved by the owner)

Settings, Support (chat stub), Rate Us (modal), History (Show all). Tasks for laying them out are created immediately
with the `needs-design` label and wait for the mockup to be approved; M1 is closed only when these are laid out too. Plus, as needed, states
that are not in Figma: empty lists, "nothing found" in search, payment error/success.

### Order of work

1. **Foundation 1: tokens and themes:** CSS variables for both themes, fonts, the shell (column up to 430 px, safe-area), theme switching
   without a flash, `.env.example`.
2. **Foundation 2: shared components** per the mockups: header (bell with badge, menu, title, search), parcel card,
   section with "Show all", bottom sheet, button, input field, bottom bar, avatar, bank card, switch.
3. **Foundation 3: `src/api/`** with mocks, shared state and session; protection of protected routes.
4. **GitHub Actions**: lint, build, e2e on every PR (can run in parallel with 1–3).
5. **Screens in parallel** (up to 3 agents): auth group; home + menu + payment; tracking; profile and cards;
   notifications; promo. Screens from design-agent come after the mockups are approved.
6. Removal of old components and dead code.

### Checks

- Playwright: every screen in both themes (screenshots in `test-results/screens/<screen>-<theme>.png`), plus scenarios:
  sign-in → home; search; payment moves the order; navigation to tracking and a stage change; adding a card (only the
  last 4 digits are visible); theme switching persists after reload; Log out closes access.
- `npm run lint`, `npm run build`, `npm run test:e2e` are green; the same in CI.

## Left to the implementer

The exact structure of components and files inside `src/`; how exactly to store the shared mock state (context,
module store: whichever is shorter); the Mapbox style and animation step; the breakdown of tasks within the
order of work; minor states (loading, hover/active) that do not contradict the mockup.
