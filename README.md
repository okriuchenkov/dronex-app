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
docker compose up -d                   # PostgreSQL 17, Mailpit и API на :8000 (миграции и демо-данные при старте)
npm ci
npm run dev                            # http://localhost:3000
```

Вход: `julia_mayer@gmail.com` и `DEMO_PASSWORD` из `backend/.env`. Письма (сброс пароля) ловит Mailpit: ящик — http://localhost:8025. Для карты в трекинге — `NEXT_PUBLIC_MAPBOX_TOKEN` в `.env.local` (см. `.env.example`); без него показывается заглушка.

API отклоняет изменяющие запросы (`POST/PATCH/PUT/DELETE`) с чужим заголовком `Origin` (`403 Forbidden origin`). Свой origin берётся из `APP_URL` (по умолчанию `http://localhost:3000`). Если открываете приложение по другому адресу (например, с телефона по адресу в сети), перечислите все адреса через запятую в `ALLOWED_ORIGINS` в `backend/.env`: `ALLOWED_ORIGINS=http://localhost:3000,http://192.168.1.10:3000`, затем `docker compose up -d api`. Тело запроса — не больше 16 КБ (`413`).

## Проверки (локально перед PR)

```bash
docker compose up -d db mail          # e2e читает письма из Mailpit
cd backend && uv sync && uv run pytest
npx playwright install chromium       # один раз, для e2e
npm run lint && npm run build && npm run test:e2e
```

e2e сам поднимает API и отдельную базу `dronex_e2e_<h>` и удаляет её после прогона. GitHub Actions не используются.

### Письма: Mailpit и Resend

По умолчанию письма уходят в Mailpit (`docker compose up -d db mail`, ящик http://localhost:8025). Чтобы слать настоящие через Resend, задайте в `backend/.env` ключи `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS`, `MAIL_FROM`, `APP_URL` (имена и пример — в `backend/.env.example`; значения и ключ API в репозиторий не попадают). После правки compose пересоздайте API: `docker compose up -d api`.
