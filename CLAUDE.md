# Dronex — отслеживание доставки посылок дронами

Мобильное веб-приложение: регистрация и вход, трекинг посылок по номеру, оплата доставки, живая карта
полёта дрона, профиль с банковскими картами, уведомления, промо. Тёмная и светлая темы.
Экраны и токены — `docs/design/README.md`, макеты каждого экрана — `docs/design/screens/*.png`.

## Стек (текущее состояние)

- Next.js **16** (только App Router: `src/app/<route>/page.tsx` → экран из `src/components/<Name>Page/`), React 19, TypeScript 5.9.
- Стили — **CSS Modules**: `<Name>.module.css` рядом с `<Name>.tsx`. Без CSS-in-JS и Tailwind. Шрифт — `next/font/local` в `src/app/layout.tsx`.
- Только мобильная версия (375 px, на широком экране — колонка до 430 px по центру).
- Данные — моки внутри компонентов, бэкенда нет.
- Проверки: `npm run lint`, `npm run build`, `npm run test:e2e` (Playwright, 375 px; скриншоты — `test-results/screens/`).
- Решения о стеке — в `docs/adr/` (текущее: `0001-stack-next16-css-modules.md`).

## Рабочий процесс

1. **Brainstorm → Spec**: уточнить требования (скилл `brainstorming`), записать спецификацию в `docs/spec/`.
2. **Plan**: план вехи в `docs/plans/` (скилл `writing-plans`), с задачами `### Task …`.
3. **Трекинг**: задачи ведутся в GitHub Projects — процесс и роли в `docs/process/task-workflow.md`,
   агенты `.claude/agents/pm/` (task-planner, design-agent, dev-agent, review-agent, qa-agent), статусы — `node .claude/helpers/board.mjs`.
4. **Координатор** — основная сессия: общается с владельцем, запускает агентов, публикует макеты design-agent, вливает PR после «да» владельца.
5. **Модели агентов**: dev/review/qa/design — Sonnet, task-planner — Haiku (`model:` во frontmatter).
   Задачи 🔒 (авторизация, платежи, данные карт и профиля) и планы вех — координатор запускает с `model: opus`.

## Правила

- Не хардкодить секреты. Только `.env.local`, в репозиторий — `.env.example`.
- Платежи — только в тестовом режиме провайдера, пока владелец явно не скажет иначе. Данные карт не хранить на клиенте.
- Код — в `src/`, тесты — в `tests/`, документация — в `docs/`. Не складывать рабочие файлы в корень.
- Цвета и шрифт — только из `docs/design/README.md`; каждый экран — в обеих темах.
