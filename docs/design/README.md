# Dronex design: source of truth

- **`screens/*.png` is the primary source**: each screen separately, cut from "Dronex UI Design.pdf" at 2x
  (390×852 pt frame → 780×1704 px). Name: `<NN>-<screen>-<dark|light>.png`.
- `ui-overview.jpg` is an overview of all screens on one sheet (small, for navigation only).
- `colors.pdf` holds the dark and light theme palettes.

## Screen files

| Files | Screen | Themes |
|---|---|---|
| `01-onboarding` | onboarding, Get started | dark |
| `02-sign-in`, `03-create-account`, `04-restore-password` | sign in, registration, password recovery | dark, light |
| `05-language` | language selection (search, list with flags) | dark, light |
| `10-home` | full home screen (scroll) | dark, light |
| `10-home-tabbar` | home with the floating bottom bar: Home · Promo · Profile | dark, light |
| `10-home-swipe-cancel` | swipe on "Expecting payment" → Cancel button | dark, light |
| `11-menu` | side menu: avatar, city, Dark theme, Home page, Support, Settings, Rate Us, Log out | dark, light |
| `12-payment` | payment sheet: card, CVV, promo code, amount, taxes, Pay | dark, light |
| `20-tracking-map`, `21-tracking-steps` | live map with the route; expanded sheet with the stages | dark only |
| `30-profile` … `35-add-card` | profile, editing, no cards, card editing, Top-up + Face ID, adding a card | dark, light |
| `40-notifications`, `41-notifications-mockup` | notifications (the second is a photo mockup) | dark only |
| `50-promo`, `51-promo-payment` | partner promo discounts; payment with a promo | dark only |

## Screens (by meaning)

1. **Registration**: onboarding ("Delivering your mail with the power of flight", Get started), Sign in, Create account,
   Restore the password, language selection. Sign-in via Facebook / Google.
2. **Home**: search by tracking number, "Expecting payment", "Current activity", "Tracking history"; side menu
   (Home page, Support, Settings, Rate Us, Log out, theme switch); parcel payment (card, promo code, amount, taxes).
3. **Tracking**: live map with the drone route, estimated time, stages: Accepted → Sent → Arriving → Completed / Delivered.
4. **User page**: profile, editing, bank cards (add, top up, Face ID unlock).
5. **Notifications**: list of delivery notifications.
6. **Promo**: partner promo discounts on delivery.

Every screen comes in dark and light themes (there are no light mockups for tracking, notifications and promo, so we build them from the tokens).
The mockups are drawn for a width of **390 pt** (iPhone 14); the app must look correct from 375 to 430 px.

## Tokens (sampled with an eyedropper from `screens/*.png`; CSS variables are in `src/app/tokens.css`)

| Role (`--color-…`) | Dark | Light |
|---|---|---|
| `accent` (buttons, active) | `#BA1B1D` | `#BA1B1D` |
| `accent-pressed` | `#7D1213` | `#7D1213` |
| `on-accent` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#101010` | `#FFFFFF` |
| `surface` (cards, fields) | `#323334` | `#F1F1F1` |
| `surface-2` | `#404040` | `#FFFFFF` |
| `text` | `#FFFFFF` | `#101010` |
| `text-secondary` | `#B3B3B3` (was `#A9A9A9`; owner's decision 2026-12-14: the date on `surface-2` cards ≈ 4.9:1) | `#595959` |
| `link` (links, error border) | `#FF6B6D` | `#BA1B1D` |
| `border` | `#404040` | `#DDDDDD` |
| `success` ("Connected") | `#3FB950` | `#008000` |
| `chip` (time badge in ParcelCard) | `#595959` | `#FFFFFF` |
| `overlay` | `rgb(0 0 0 / 60%)` | `rgb(0 0 0 / 40%)` |

Secondary text and `link` are lighter/darker than in the mockup for a contrast ≥ 4.5:1 (owner's decision 2026-12-14): `#8C8C8C` and `#BA1B1D` are unreadable on dark cards.

Owner's decision 2026-12-14: `success` in the dark theme is `#3FB950` (contrast on surface ≥ 4.5:1); new `chip` token (the light value was sampled from `10-home-light.png`); the inactive button is gray (`surface` background, `text-secondary` text), the loading spinner stays red.

Radii: `--radius-s` 6, `--radius-m` 10, `--radius-l` 20, `--radius-pill` 60 px. Samples are on the `/design-system` page.

Fonts: **Kallisto** (`public/fonts/kallisto.otf`) for headings; **Inter** for body text (a free replacement for Forma DJR Micro from the mockup).
Icons are in `public/*.svg`. The logo is `public/logo.png`.

Before working on a screen, open its PNG from `screens/`; do not invent new colors. If something is missing from the mockup, it is an open question for the owner.
