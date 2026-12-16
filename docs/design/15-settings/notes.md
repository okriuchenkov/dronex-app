# M1.13 Settings and language selection: notes

File: `index.html` (390 px frames, dark and light theme). Variables are as in the plan (Task 1).

## What is drawn
- `/settings`: Language (flag + current language + chevron), Dark theme (switch, in sync with the side menu); after changing the language (Deutsch); focus on a row and on the switch.
- `/language` (per `05-language-*`): list with flags and radios, search, search "deu" (one result), Deutsch selected, "Nothing found", focus on a row.

## Decisions
- Rows ≥ 64 px, tap targets ≥ 44 px; the "back + title" header is like Notifications.
- The language choice is applied immediately on tap; back returns to Settings (in Figma a red block button is visible at the bottom, its label is not visible, so I did not draw it; see question 1).
- A hint under the rows: the interface stays in English (per plan Task 13).
- White flags (Japanese, Indonesia, Poland) got a thin border so they do not blend into the light theme. The flags in the mockup are simplified SVGs; the app needs real ones.
- Tokens: `--color-text-secondary` in the dark theme `#A9A9A9` (contrast ≥ 4.5 on cards; `#8C8C8C` gives ≈ 3.2), `--color-border` `#5A5B5C`/`#B5B5B5` is a guess. Awaiting approval (see #14).

## Components
Reuse: the screen header, SearchField (from home/language), the theme switch from SideMenu, icons `public/*.svg`. Add: `SettingsRow`, `LanguageItem` (flag + radio), `Toggle` (if there is no separate one).

## Open questions for the owner
1. Is the red button at the bottom of the language screen needed (as `05-language` hints)? If so, what label (Apply/Done)?
2. The language list: which exactly (Figma has 8 visible + scrolling; I added Italian, Polish as an example).
3. The icons on the Settings rows (gear/house) are temporary; Figma has no Settings screen.
4. Are other Settings items needed (notifications, log out)? Currently only Language and Theme.
