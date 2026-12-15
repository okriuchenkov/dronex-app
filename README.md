# Dronex

Мобильное веб-приложение для отслеживания доставки посылок дронами. Контекст и правила — `CLAUDE.md`.

```
Браузер ──/api/*──▶ Next.js (rewrites) ──▶ FastAPI ──▶ PostgreSQL
 (тот же адрес,        :3000                 :8000        :5432
  cookie HttpOnly)
```

Браузер говорит только с Next; `/api/*` Next перенаправляет в FastAPI (`API_URL`, по умолчанию `http://localhost:8000`).
Решение — `docs/adr/0002-backend-fastapi-same-origin.md`, подробности и ограничения — `docs/handover/m2.md`.

## Запуск

Нужны Docker, Node ≥ 20.9 и [uv](https://docs.astral.sh/uv/).

```bash
cp backend/.env.example backend/.env   # заполните значения (пароль БД, DATABASE_URL, DEMO_PASSWORD)
docker compose up -d                   # PostgreSQL 17 + API на :8000 (миграции и демо-данные при старте)
npm ci
npm run dev                            # http://localhost:3000
```

Вход: `julia_mayer@gmail.com` и `DEMO_PASSWORD` из `backend/.env`. Для карты в трекинге — `NEXT_PUBLIC_MAPBOX_TOKEN` в `.env.local` (см. `.env.example`); без него показывается заглушка.

## Проверки (локально перед PR)

```bash
cd backend && uv sync && uv run pytest
npx playwright install chromium       # один раз, для e2e
npm run lint && npm run build && npm run test:e2e
```

e2e сам поднимает API и отдельную базу `dronex_e2e_<h>` и удаляет её после прогона. GitHub Actions не используются.
