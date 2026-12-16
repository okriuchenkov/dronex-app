# Dronex

Мобильное веб-приложение для отслеживания доставки посылок дронами. Контекст и правила — `CLAUDE.md`.

**Оплата и real-time (M4).** Доставка оплачивается через plata by mono в **тестовом режиме** (страница mono, подписанные вебхуки,
отмена до вылета с возвратом, история транзакций; тестовая карта — любой номер, верный по алгоритму Луна, например
`4242 4242 4242 4242`; без `MONO_TOKEN` остаётся оплата демо-картой). Полёт дрона ведёт сервер: положение, этапы, ETA с событиями
(ветер, задержки) приходят по WebSocket. Итог — [`docs/handover/m4.md`](docs/handover/m4.md).

```
Браузер ──/api/*──▶ Next.js (proxy.ts) ──▶ FastAPI ──▶ PostgreSQL
 (тот же адрес,        :3000                 :8000        :5432
  cookie HttpOnly)
```

Браузер говорит только с Next; `/api/*` `src/proxy.ts` перенаправляет в FastAPI (`API_URL`, по умолчанию `http://localhost:8000`).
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

API отклоняет изменяющие запросы (`POST/PATCH/PUT/DELETE`) с чужим заголовком `Origin` (`403 Forbidden origin`). Свой origin берётся из `APP_URL` (по умолчанию `http://localhost:3000`). Если dev-сервер открыт не по `APP_URL` (другой порт, адрес в сети, телефон), вход и любые изменения получат 403. Тогда перечислите все адреса через запятую в `ALLOWED_ORIGINS` в `backend/.env`: `ALLOWED_ORIGINS=http://localhost:3000,http://192.168.1.10:3000`, затем `docker compose up -d api`. Тело запроса — не больше 16 КБ (`413`).

После обновления до M3 перезапустите API: `docker compose up -d api`. При старте применится миграция `0003` (таблица попыток `attempts`), а uvicorn запустится с `--no-proxy-headers`.

Ручная проверка production-сборки: `API_URL` (и `PROXY_SECRET`, если он задан у API) `src/proxy.ts` читает во время работы, поэтому задавайте их при запуске: `npm run build && API_URL=http://localhost:8000 npx next start` (на :3000 вместо `npm run dev`; другой порт `-p` добавьте в `ALLOWED_ORIGINS`). Строгая CSP (без `'unsafe-eval'`) и HSTS включены только в такой сборке.

## Деплой

Демо: https://dronex-app.vercel.app — кнопка «Try demo»; первый заход после простоя — до минуты.

Vercel (Next) → Render (API, Docker) → Neon (PostgreSQL), бесплатные тарифы: API засыпает без запросов, первый заход
после паузы — до минуты (экран «Waking up the server…»). Посетители входят кнопкой «Try demo». Аккаунты, переменные,
секрет прокси, откат и чек-лист проверки — [`docs/deploy.md`](docs/deploy.md).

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

## Безопасность

Модель угроз — [`docs/security/threat-model.md`](docs/security/threat-model.md): активы, точки входа, угрозы STRIDE со
ссылками на код и тесты, секреты, аудит зависимостей, остаточные риски. Коротко:

- **Лимиты попыток** (`backend/app/limits.py`): вход, текущий пароль в профиле, регистрация, сброс пароля. Сверх лимита —
  `429 Too many attempts. Try again in N minutes.` и `Retry-After`. В таблице `attempts` только sha256 ключей. IP — адрес
  соединения (uvicorn с `--no-proxy-headers`), `X-Forwarded-For` не читается. Если у API задан `PROXY_SECRET`, запросы без
  него получают `403` (кроме `GET /api/health`), а IP посетителя берётся из `X-Client-IP`, который ставит `src/proxy.ts`.
- **Границы API** (`backend/app/errors.py`): тело больше 16 КБ — `413`, чужой `Origin` — `403`, только JSON — `415`,
  на всех ответах `Cache-Control: no-store` и `X-Content-Type-Options: nosniff`, 500 без деталей.
- **Страницы** (`src/proxy.ts`, `src/lib/csp.ts`): CSP с nonce на каждый запрос (в production без `'unsafe-inline'` и
  `'unsafe-eval'` для скриптов), `frame-ancestors 'none'`, HSTS (production), `nosniff`, `Referrer-Policy`, `Permissions-Policy`.
- **Сброс пароля**: ссылка `/restore/new#token=…`, токен во фрагменте не попадает в журналы и `Referer`.
- **Чистка** (`backend/app/cleanup.py`): при старте API удаляются истёкшие сессии, ссылки сброса и попытки старше суток.
- Выкладка (Vercel + Render + Neon): пошагово, со списком переменных (`DATABASE_URL`, `PROXY_SECRET`, `API_URL`, `APP_URL`, `ALLOWED_ORIGINS`, `SESSION_COOKIE_SECURE`, `RESEND_API_KEY`, `MAIL_FROM`, `NEXT_PUBLIC_MAPBOX_TOKEN`) — `docs/deploy.md`. Если задан `RESEND_API_KEY`, письма идут через HTTP API Resend, иначе по SMTP. `RESEND_API_KEY` задаётся только в Render, не в локальном `backend/.env` (иначе e2e уйдут мимо Mailpit).
- Секреты — только в `backend/.env` и `.env.local` (в git не попадают); данные карт — только brand, last4, exp, holder.

Что проверяется только на живом HTTPS-адресе (`client_ip` за прокси, HSTS, `Secure`-cookie, CSP с картой Mapbox,
расписание чистки), передано вехе «Деплой» — см. [`docs/handover/m3.md`](docs/handover/m3.md); итог M3b и проверка на проде —
[`docs/handover/m3b.md`](docs/handover/m3b.md). Оплата mono и WebSocket на проде (`MONO_TOKEN`, `MONO_UAH_PER_USD`, `PUBLIC_WS_URL`) — `docs/deploy.md`, итог M4 — [`docs/handover/m4.md`](docs/handover/m4.md).
