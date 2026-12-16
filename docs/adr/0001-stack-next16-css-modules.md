# ADR 0001: Next 16 + App Router, CSS Modules, Playwright

Date: 2026-12-14. Status: accepted.

## Context

The project was on Next 13.5 and React 18, with routes in two systems (`src/app` and `src/pages`).
Styles were on Emotion (`@emotion/styled`) and styled-components (only `createGlobalStyle`) at the same time.
styled-components has been in maintenance mode since March 2025, and runtime CSS-in-JS does not get along with the server
components of the App Router. The Kallisto font was not loading. There were no tests.

## Decision

- **Next 16.5, React 19.3, TypeScript 5.9** (TS 7 is not yet supported by `eslint-config-next`). Node ≥ 20.9.
- **App Router only**: `src/app/<route>/page.tsx` renders the screen from `src/components/<Name>Page/`.
  Interactive screens are marked `'use client'`.
- **CSS Modules** instead of CSS-in-JS: `<Name>.module.css` next to `<Name>.tsx`, classes `s.Name`.
  Variants — modifier classes or native pseudo-classes (`:disabled`), not props.
  Themes (M1) — CSS variables from `docs/design/README.md` on `[data-theme]`. No new dependencies for styles.
- **Font** — `next/font/local` in `src/app/layout.tsx`.
- **ESLint 9** flat config (`eslint.config.mjs`); `next lint` was removed in Next 16 → `npm run lint` = `eslint .`.
- **Playwright** (`npm run test:e2e`): mobile viewport 375 px, tests in `tests/`,
  screen screenshots in `test-results/screens/` to compare with the mockup.

## Rejected options

- Tailwind — long strings of classes, the owner does not want it.
- Keep Emotion — runtime, friction with RSC, the ecosystem is not developing.
- vanilla-extract / Panda — typed themes, but an extra build plugin and a Turbopack compatibility question;
  for a mobile app on mocks CSS Modules are enough.

## Consequences

The old screens were converted 1:1 (colors are still hardcoded); the move to tokens and the light theme is in M1.
