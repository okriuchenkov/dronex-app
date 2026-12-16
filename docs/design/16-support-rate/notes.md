# M1.14 Support (AI chat stub) and Rate Us: notes

File: `index.html` (390 px frames, dark and light theme). Variables are as in the plan (Task 1).

## What is drawn
- `/support`: "back + Support" header, assistant icon, COMING SOON badge, "AI assistant is coming soon", sample questions (inactive), an inactive input field and send button (`disabled`, not focusable).
- Rate Us (a modal over the home screen, dimmed with `--color-overlay`): initial (0 stars, Submit inactive), 4 stars (label "Very good", Submit active), focus on a star (ring), "Thank you!" (checkmark, saved rating, Close).

## Decisions
- Rate Us is a centered dialog, not a sheet: the content is short, and it differs from the payment sheet (`12-payment`). Closing: ×, Esc, Close button. Role `dialog`, `aria-modal`, the stars are a `radiogroup` (arrows switch), each star is 48×48.
- Selected stars use the accent color, empty ones are outlined (icon `rate_icon.svg`). The label under the stars repeats the choice by more than color alone.
- The sample questions are static, not buttons, so as not to promise a working chat.
- In the dark theme the selected star is slightly lighter than the accent (`#E0393C`) for contrast with the dark dialog, pending approval; the dark `--color-text-secondary` is `#A9A9A9` (see #14).

## Components
Reuse: the screen header, the Pill/Primary button, icons `support_icon.svg`, `rate_icon.svg`. Add: `RateUsDialog` (+ `StarRating`), `ChatPlaceholder`.

## Open questions for the owner
1. Can a user rate again (after "Thank you", does the dialog show the previous rating or an empty one on the next open)? Currently "Thank you" shows the saved one.
2. Is a comment field needed in Rate Us (it is not in the spec, so I did not draw it)?
3. The stub texts and sample questions are mine; please confirm.
4. The assistant icon is temporary (`support_icon`); is a branded one needed?
