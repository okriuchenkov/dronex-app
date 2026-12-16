# M3b.3: "Try demo" and "Waking up the server…" (#119)

Mockup: `index.html` (390 px frames, dark and light themes). Sign In states: normal, focus on Try demo, loading, 429 error. The waking-up screen: over Sign In and over `/home`, both themes.

## Decisions
- **Try demo** is a `Button variant="ghost"` (already exists), right under "Next", the same 54 px size. It is secondary so that signing in stays the primary action. Under it is a single 14 px `text-secondary` explanation line (like `hint` in TextField): "No sign-up needed: we create a demo account for you."
- **Loading:** Try demo shows a spinner instead of the label (`aria-busy`), and "Next" is inactive too (gray), so that two forms cannot be submitted.
- **429:** "Too many attempts. Try again in N minutes." in the existing `.error` (red `link`, 14 px, `role="alert"`) at the end of the form, under the explanation. For N=1, "1 minute".
- **Waking up:** a full-screen `overlay` + background blur, a `surface` card in the center (in light, `bg` with a `border` frame): a 44 px red spinner, the Kallisto heading "Waking up the server…", the line "Our free server sleeps when idle. It can take up to a minute to wake up." The text sits on the card, so the contrast does not depend on the screen underneath (≥ 4.5:1 by the tokens). `role="status"` + `aria-live="polite"`; focus and clicks under the screen are blocked; it cannot be closed and disappears when the request finishes. `prefers-reduced-motion`: a slow spinner, as in `Spinner`.

## Components
Reuse: `AuthScreen` (the form and `.error`), `Button` (ghost), `Spinner`. Add: the "WakeScreen" overlay (card + a larger `Spinner`). No new colors.

## Approved by the owner (2026-12-15)
The mockup is approved as is. Decisions on the open questions:
- There is no seconds counter or progress on the waking-up screen, only the spinner and text.
- If the request hangs longer than ~90 s, the waking-up screen is hidden and the existing `LoadError` with "Try again" is shown
  (there is no separate screen).
