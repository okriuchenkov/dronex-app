# Dronex — отслеживание доставки посылок дронами

Мобильное веб-приложение: регистрация и вход, трекинг посылок по номеру, оплата доставки, живая карта
полёта дрона, профиль с банковскими картами, уведомления, промо. Тёмная и светлая темы.
Экраны и токены — `docs/design/README.md`, макеты каждого экрана — `docs/design/screens/*.png`.

## Стек (текущее состояние)

- Next.js **16** (только App Router: `src/app/<route>/page.tsx` → экран из `src/components/<Name>Page/`), React 19, TypeScript 5.9.
- Стили — **CSS Modules**: `<Name>.module.css` рядом с `<Name>.tsx`. Без CSS-in-JS и Tailwind. Шрифт — `next/font/local` в `src/app/layout.tsx`.
- Только мобильная версия (375 px, на широком экране — колонка до 430 px по центру).
- Бэкенд — `backend/`: FastAPI, SQLAlchemy 2 async + asyncpg, Alembic, Pydantic 2, Python 3.13, `uv`; PostgreSQL 17 в `docker compose`.
  Браузер ходит на тот же адрес `/api/*`, `src/proxy.ts` перенаправляет его в FastAPI с секретом прокси и IP посетителя (`API_URL`, по умолчанию `http://localhost:8000`, и `PROXY_SECRET` читаются во время работы); сессия — HttpOnly-cookie. Все экраны на API, моков нет.
- Структура `backend/`: `app/routers/` (эндпоинты), `app/models.py`, `app/seed.py` (демо-данные), `app/clock.py` (время), `app/envfile.py` (поиск `backend/.env` в worktree), `app/errors.py` (ошибки и границы API: 413, Origin, заголовки), `app/limits.py` (лимиты попыток, `client_ip`), `app/cleanup.py` (чистка старых записей при старте), `app/demo.py` («Try demo»: демо-аккаунт на посетителя), `app/flight.py` (план и состояние полёта), `app/payments.py` + `app/mono.py` (оплата plata by mono: счета, подписанные вебхуки, сверка, возврат), `app/realtime.py` (WebSocket `/ws`: пропуск, рассылка тиков), `start-prod.sh` (старт на проде: миграции, каталог, uvicorn), `migrations/` — Alembic, `tests/` — pytest.
- Фронтенд: `src/proxy.ts` (Next 16, бывший middleware) — CSP с nonce и заголовки страниц; сама CSP — `src/lib/csp.ts`. Модель угроз — `docs/security/threat-model.md`.
- Проверки (локально, GitHub Actions не используем): `docker compose up -d db mail && cd backend && uv run pytest` (`mail` — Mailpit, нужен и для e2e; агенты вызывают `uv` как `~/.local/bin/uv`); `npm run lint`, `npm run build`, `npm run test:e2e` (Playwright, 375 px, на настоящем бэкенде; скриншоты — `test-results/screens/`).
- Решения о стеке — в `docs/adr/` (`0001-stack-next16-css-modules.md`, `0002-backend-fastapi-same-origin.md`). Запуск — `README.md`, выкладка — `docs/deploy.md`, состояние вехи — `docs/handover/m4.md` (предыдущая — `m3b.md`).

## Рабочий процесс

1. **Brainstorm → Spec**: уточнить требования (скилл `brainstorming`), записать спецификацию в `docs/spec/`.
2. **Plan**: план вехи в `docs/plans/` (скилл `writing-plans`), с задачами `### Task …`.
3. **Трекинг**: задачи ведутся в GitHub Projects — процесс и роли в `docs/process/task-workflow.md`,
   агенты `.claude/agents/pm/` (task-planner, design-agent, dev-agent, review-agent, qa-agent), статусы — `node .claude/helpers/board.mjs`.
4. **Координатор** — основная сессия: общается с владельцем, запускает агентов, публикует макеты design-agent, вливает PR сам после ревью и QA, не спрашивая владельца (решение владельца 2026-12-15).
5. **Модели агентов**: dev/review/qa/design — Sonnet, task-planner — Haiku (`model:` во frontmatter).
   Задачи 🔒 (авторизация, платежи, данные карт и профиля) и планы вех — координатор запускает с `model: opus`.

## Правила

- Не хардкодить секреты. Только `.env.local` и `backend/.env`, в репозиторий — `.env.example`. Файлы `.env*` не копировать, не читать и не печатать.
- Платежи — только в тестовом режиме провайдера, пока владелец явно не скажет иначе. Данные карт не хранить на клиенте и на сервере (только brand, last4, exp, holder).
- Код — в `src/`, тесты — в `tests/`, документация — в `docs/`. Не складывать рабочие файлы в корень.
- Цвета и шрифт — только из `docs/design/README.md`; каждый экран — в обеих темах.
