# ADR 0001: Next 16 + App Router, CSS Modules, Playwright

Дата: 2026-12-14. Статус: принято.

## Контекст

Проект стоял на Next 13.5 и React 18, маршруты в двух системах (`src/app` и `src/pages`).
Стили одновременно на Emotion (`@emotion/styled`) и styled-components (только `createGlobalStyle`).
styled-components с марта 2025 в режиме поддержки, а runtime CSS-in-JS плохо дружит с серверными
компонентами App Router. Шрифт Kallisto не загружался. Тестов не было.

## Решение

- **Next 16.5, React 19.3, TypeScript 5.9** (TS 7 пока не поддерживается `eslint-config-next`). Node ≥ 20.9.
- **Только App Router**: `src/app/<route>/page.tsx` рендерит экран из `src/components/<Name>Page/`.
  Интерактивные экраны помечены `'use client'`.
- **CSS Modules** вместо CSS-in-JS: `<Name>.module.css` рядом с `<Name>.tsx`, классы `s.Name`.
  Варианты — модификаторы-классы или нативные псевдоклассы (`:disabled`), не пропсы.
  Темы (M1) — CSS-переменные из `docs/design/README.md` на `[data-theme]`. Новых зависимостей для стилей нет.
- **Шрифт** — `next/font/local` в `src/app/layout.tsx`.
- **ESLint 9** flat config (`eslint.config.mjs`), `next lint` в Next 16 удалён → `npm run lint` = `eslint .`.
- **Playwright** (`npm run test:e2e`): мобильный viewport 375 px, тесты в `tests/`,
  скриншоты экранов в `test-results/screens/` для сверки с макетом.

## Отклонённые варианты

- Tailwind — длинные строки классов, владелец не хочет.
- Оставить Emotion — runtime, трения с RSC, экосистема не развивается.
- vanilla-extract / Panda — типизированные темы, но лишний плагин сборки и вопрос совместимости с Turbopack;
  для мобильного приложения на моках CSS Modules хватает.

## Последствия

Старые экраны сконвертированы 1:1 (цвета пока захардкожены); перевод на токены и светлую тему — в M1.
