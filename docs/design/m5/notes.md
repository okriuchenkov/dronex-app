# M5.3: assistant chat (#167)

Mockup: `index.html`. 14 screens x dark and light, 390 px frames, tokens and fonts only from `docs/design/README.md`. Texts in English; the fixed texts are exactly those of the plan's Global Constraints.

## Screens and states (numbers match the captions)
1. Empty chat: "How can I help?", four suggestions (tap = send), the "Answers by Google Gemini. Demo data only." line under the input. "Clear chat" is hidden while there are no messages.
2. Empty chat with keyboard focus on the input (focus ring, as in the other mockups).
3-5. Main scenario: (3) the question and a status line "Checking order HS…" with a small spinner (`role="status"`), the input disabled while a turn runs; (4) the answer streams, with a caret; (5) done: one line per parcel (HS412907318UA delayed by a headwind, +1.5 min; HS709314552KB on time) and an "Open live map" button under the answer, only for the delayed one.
6. A reply with "Open order" ("What did I pay?"), a long question that wraps, several exchanges.
7. "Clear chat" in the header opens a confirmation card over a blur (like the cancel confirmation in M4); focus on the safe "Keep chat".
8-9. Limits: "You've used today's messages" and "The assistant is resting — try again tomorrow" as a notice inside the chat; the input is disabled with the reason as its placeholder.
10. Error inside the conversation (`assistant_failed` / `assistant_timeout`): a message with an icon and text, a "Try again" button, the input stays active.
11. Loading the stored conversation on open (spinner).
12. Non-demo account: "The assistant is available in the demo", no input, "Back to home".
13. Entry point on home. 14. Entry point on tracking: "Ask about this order".

## Decisions
- Looks like the app: header like the tracking screen (round back button, Kallisto title), `surface` bubbles, the accent only for the user's bubble and the main action, 54 px field and 6 px button radius as in the forms.
- No status by color alone; errors have an icon and text. Tap targets >= 44 px, secondary text on `surface` >= 4.5:1 by tokens.
- No tab bar on this screen: it is a conversation, the input takes the bottom.
- `prefers-reduced-motion`: a slower spinner; the caret does not blink in the mockup.
- One action button per answer; both kinds open `/track/{orderId}`.

## Components
Reuse: `AppHeader` style, `Button`, `Spinner`, `ConfirmDialog`, `LoadError`, `TextField`, the `EmptyState` look. Add: `AssistantPage`, message bubble (user / assistant), status line, suggestion row, notice (limit/error), the home entry card, and the "Ask about this order" button on `LiveTrackingPage`.

## Proposals for the owner to decide
1. **Home entry**: a card "Ask the assistant" between the search field and "Current activity" (red outline). Alternatives: a side-menu item, or a floating button.
2. **Tracking entry**: a ghost button "Ask about this order" at the bottom of the sheet, under the flight-event row; it opens the chat with "Where is my parcel <tracking number>?" prefilled (not sent).
3. **No tab bar** on the chat (back button only).
4. Texts not fixed by the spec, invented here: "How can I help?", "Ask about your orders, delays and payments.", "Clear this chat?", "Something went wrong", "The answer didn't come through. Your question was not saved.", "Try again", "Waiting for the answer…", the demo-only hint ('Tap "Try demo"…'), "Your daily limit resets tomorrow.". "Checking order HS…" is shown as given in the task; the real status will carry the full tracking number.
5. The IP and service limits reuse the user-limit look with their own text (only three texts are fixed).
6. `assistant_busy` (409, double send) has no frame: the input is already disabled during a turn.

## Owner's decision (2026-12-17)

Approved as drawn, including proposals 1–6: the home entry card, the "Ask about this order" button on tracking (prefilled, not sent), no tab bar on the chat, the invented texts, the IP and service limits in the user-limit look, no frame for `assistant_busy`.
