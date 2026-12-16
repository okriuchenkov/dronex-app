# M4.5: payment, tracking with events, transaction history (#137)

Mockup: `index.html`. 390 px frames, 15 screens in dark and light themes. Colors and fonts only from `docs/design/README.md` (`success` is taken from there too). Texts are in English.

## Screens and states
1. **Payment sheet** (extends `12-payment`): a "Payment method" radio group.
   - "plata by mono" (default): a logo tile, the line "Pay in UAH: ₴1,018.44"; under it a dashed frame with a "Test mode" badge and "Use card 4242 … with any future date and any CVV."; under the button "You'll continue on the plata by mono page".
   - "Saved card" (4465 **** 0055): a "Demo" badge and the explanation "Simulation: no real charge. The order is paid instantly."; the CVV field as in the `12-payment` mockup. Keyboard focus on the option is shown.
   - Pay pressed: a gray button with a spinner (`aria-busy`) while redirecting to mono.
   - Promo code, Amount, Taxes: as in the approved mockup.
2. **`/order/{id}/paid`**: "Confirming payment…" (44 px spinner, `role="status"`); "Payment didn't go through" (a red circle with a cross, "Pay $24.84" and "Back to home").
3. **Tracking**: the Accepted stage with a "Takeoff in 0:24" card (`role="timer"`, progress bar) and a "Cancel order" button (ghost, red outline); the cancel confirmation is a card over a blur like "Waking up" (focus on the safe "Keep order"); the "Order cancelled" state (the route is dashed gray, no drone, a "View transactions" link); in flight, an event row "Headwind, +2 min" with a chip and "Estimated time moved from 5:55 PM". The other events ("Holding position, +1 min") use the same component with a pause icon.
4. **"Delivered" toast** over any screen (shown over the profile): at the top under the status bar, `role="status"`, the "View" zone ≥ 44 px, leads to tracking. Auto-hides after ~6 s (proposal).
5. **Transaction history**: a row = an icon (↑ payment, ↓ refund), "Payment/Refund" + the tracking number (a long one is truncated with an ellipsis), provider and date, on the right the amount in `$`, ₴ for mono (the simulation has no ₴), status. Statuses: Paid / Refunded (`success`), Pending (`text-secondary`), Failed / Refund failed (`link`). States: many rows, empty, loading (skeleton), error with "Try again".
6. **Navigation**: proposal: a "Transactions" item in the side menu between "Home page" and "Support" (the profile already has a lot, and the menu is reachable from every screen). Alternative: a "Transactions" link in the profile.

## Decisions
- Status is never conveyed by color alone: there is always text (color blindness). The refund amount is green with a "+" sign.
- Cancellation is hidden after takeoff (no button) rather than inactive: there is nothing to explain.
- Contrast by tokens: secondary text ≥ 4.5:1 on `surface`/`bg` in both themes; tap targets ≥ 44 px.
- `prefers-reduced-motion`: a slower spinner, a skeleton without pulsing.

## Components
Reuse: `PaymentSheet` (add a method group), `LiveTrackingPage` (stages, sheet), `Button`, `Spinner`, `LoadError`, the overlay card from `WakeScreen`, the menu, the `ParcelCard` style for rows. Add: `PaymentMethodOption`, `TakeoffCountdown`, `FlightEventRow`, `DeliveredToast`, `TransactionsPage` + `TransactionRow`, `ConfirmDialog`, a "receipt" icon (drawn inline in the mockup, not in `public/icons`).

## Open questions for the owner
1. **The mono test card**: the mockup has the placeholder "4242 …"; check the number, expiry and CVV against the mono documentation. The ₴ rate (41 ₴/$ in the mockup: ₴1,018.44 = $24.84) is also a placeholder, the value comes from `MONO_UAH_PER_USD`.
2. Where does "Transactions" go: the menu (proposed) or the profile?
3. Texts of the "Refund failed" states: is a hint needed ("Contact support")? Currently only the status, with no new functionality.
4. Is auto-hiding the "Delivered" toast after ~6 s acceptable?
5. Figma has no light mockups of tracking and the map, so the light variant is built from the tokens and the map is schematic.

## Owner's decisions (2026-12-16)
The mockups are approved.
- "Transactions" goes in the side menu between "Home page" and "Support".
- There is no hint under "Refund failed", only the status.
- The "Delivered" toast hides itself after ~6 s.
- The mono test card number and the ₴/$ rate are placeholders, to be checked in #135 against the mono documentation and `MONO_UAH_PER_USD`.
- The light tracking is built from the tokens.
