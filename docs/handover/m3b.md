# Передача знаний: веха M3b (деплой)

Состояние на 2026-12-16: веха закрыта. Сайт — https://dronex-app.vercel.app, API — https://dronex-api-naxe.onrender.com
(напрямую отвечает `403`); проверка на проде пройдена (раздел 5). Спецификация —
[`docs/spec/2026-12-15-m3b-deploy-design.md`](../spec/2026-12-15-m3b-deploy-design.md), план —
[`docs/plans/2026-12-15-m3b-deploy.md`](../plans/2026-12-15-m3b-deploy.md), инструкция выкладки — [`docs/deploy.md`](../deploy.md),
модель угроз — [`docs/security/threat-model.md`](../security/threat-model.md), предыдущая веха — [`m3.md`](m3.md).

Зачем: живое демо по ссылке для портфолио. Работодатель открывает сайт и одним кликом попадает в приложение с данными.
Заодно на настоящем HTTPS проверяется то, что M3 локально проверить не могла (`m3.md`, раздел 6): IP клиента за прокси,
HSTS, `Secure`-cookie, CSP с картой Mapbox.

## 1. Что сделано (задачи #117–#122)

| Задача | PR | Итог |
|---|---|---|
| #117 M3b.1 🔒 | #125 | Прокси `/api/*` в `src/proxy.ts` с `X-Client-IP` и `X-Proxy-Secret`, проверка секрета в `_Boundaries`, `client_ip` из `X-Client-IP` только с верным секретом, IPv6 по `/64` (`ip_key`), `GET /api/health`; rewrite из `next.config.js` убран |
| #118 M3b.2 🔒 | #124 | `POST /api/auth/demo`: демо-аккаунт на посетителя (`app/demo.py`, `User.is_demo`, миграция `0004`), лимиты 5/ч на IP и 300/сутки, чистка демо старше суток; сид каталога отделён от сида Julia (`seed --catalog`) |
| #119 M3b.3 | #123 | Макеты «Try demo» и «Waking up the server…», обе темы: `docs/design/m3b-demo/` |
| #120 M3b.4 | #126, #128 | Кнопка «Try demo», экран пробуждения, повтор `GET` при 502/503/504 в `src/api/http.ts`; #128 — стабильный возврат фокуса после экрана пробуждения |
| #121 M3b.5 | #127 | `backend/start-prod.sh`, почта через HTTP API Resend, `docs/deploy.md`, ссылка `?token=` больше не принимается |
| #122 M3b.6 🔒 | #129, #130, #131 | #129 — модель угроз, README, CLAUDE.md, этот handover; #130 — `envfile.env_path` в Docker-образе; #131 — `DATABASE_URL` и другие настройки не попадают в лог при ошибке разбора, результаты проверки на проде. Выкладка — владелец, проверка — координатор (2026-12-16) |

Проверки, как их сообщили PR: #127 — pytest 163, e2e 211; #126 — pytest 150, e2e 215; #128 — `waking.spec.ts` и
`demo.spec.ts` × 8 повторов, 96 passed; PR #131 — pytest 167.

## 2. Как это работает

**Схема.** Браузер → Vercel (Next, `src/proxy.ts`) → Render (FastAPI в Docker, `backend/start-prod.sh`) → Neon (PostgreSQL).
Браузер по-прежнему ходит только на свой адрес `/api/*`, cookie сессии `SameSite=Lax`, CORS не нужен.

**Прокси и секрет.** `src/proxy.ts` для `/api` и `/api/*` (отдельная запись матчера, без исключения prefetch) делает
`NextResponse.rewrite` на `API_URL` и подменяет заголовки запроса:
- `x-client-ip` — на Vercel (`process.env.VERCEL`) из `x-real-ip`, который Vercel ставит сам; вне Vercel всегда `127.0.0.1`
  (клиент мог бы подделать `x-real-ip`);
- `x-proxy-secret` — из `PROXY_SECRET`, а если он не задан, заголовок браузера удаляется.

`API_URL` и `PROXY_SECRET` — переменные сервера (не `NEXT_PUBLIC_*`), читаются во время работы и в сборку не попадают.

В API (`backend/app/errors.py`, `_Boundaries`) секрет проверяется первым, `hmac.compare_digest`. Неверный или отсутствующий
секрет → `403 {"message": "Forbidden", "field": null}` с `no-store`/`nosniff`; пропускается только `GET /api/health`
(`{"ok": true}`, без БД: проверка Render). С верным секретом ставится `scope["state"]["via_proxy"]`, и `limits.client_ip`
берёт IP из `X-Client-IP`. Если `PROXY_SECRET` пуст (локально, pytest), всё как в M3: адрес соединения, `X-Client-IP`
не читается. `X-Forwarded-For` не читается нигде, uvicorn и на проде запускается с `--no-proxy-headers`.

**IPv6 по `/64`.** `limits.ip_key` вызывается внутри `client_ip`, поэтому `/64` получают все ключи с IP, включая e-mail+IP
входа. `::ffff:a.b.c.d` считается как свой IPv4.

**«Try demo».** `POST /api/auth/demo` (`routers/auth.py::demo`):
1. `demo.catalog` — магазины из сида каталога; нет — `503 Demo is not available`, попытка не тратится;
2. `hit` по правилам `DEMO` (5/ч на IP, `per_ip`) и `DEMO_ALL` (300/сутки на сервис) под advisory-lock;
3. `demo.purge_old` — удаление демо старше суток;
4. `demo.create` — пользователь `demo-<uuid>@demo.dronex.invalid`, имя Julia Mayer, случайный пароль (только хеш), данные
   через общий с сидом `fill_demo` с уникальными номерами трекинга (при коллизии до 3 попыток в `begin_nested`);
5. сессия, ответ `201 {email, name}`.

Демо-пользователи и их заказы, карты, сессии удаляются каскадом: при старте API (`cleanup.run`) и перед каждым новым демо.
На проде Julia не создаётся: `start-prod.sh` запускает только `python -m app.seed --catalog`.

**Экран пробуждения.** `src/api/http.ts`: запрос дольше 3 с показывает «Waking up the server…» (`WakingUp` в
`src/app/layout.tsx`, остальное содержимое `body` на это время `inert`). Через 90 с (`GIVE_UP`) экран скрывается. `GET`
обрывается и даёт ошибку экрана, `POST` не обрывается и не повторяется. На Sign In после 90 с показывается `LoadError`
с «Try again». Повторяются только `GET` при 502/503/504 (паузы от 0,5 до 5 с, всего до 90 с).

**Старт на проде.** `backend/start-prod.sh`: `alembic upgrade head`, `python -m app.seed --catalog`,
`uvicorn … --port "${PORT:-8000}" --no-proxy-headers`. Это Docker Command в Render. `CMD` в `Dockerfile` и compose не менялись.

**Почта.** `app/mail.py::send`: если задан `RESEND_API_KEY` — POST `https://api.resend.com/emails` через `urllib`
(таймаут 10 с, свой `User-Agent`), иначе SMTP как раньше (локально Mailpit). Ошибки не пробрасываются, в журнал идут
только домен получателя и тип ошибки.

**Ссылка сброса.** `/restore/new` читает только `#token=`; старая форма `?token=` показывает «invalid or expired».

## 3. Решения владельца

- Хостинг бесплатный, со сном: Render Free + Neon Free + Vercel, домен `*.vercel.app`. Первый заход после паузы — до минуты.
- Посетители входят через «Try demo»: у каждого свой аккаунт. Общий демо-аккаунт с паролем на экране отклонён.
- Resend без своего домена: письма сброса на проде доходят только владельцу.
- Макеты `docs/design/m3b-demo/` утверждены как есть (2026-12-15): «Try demo» — вторичная кнопка под «Next» с подсказкой,
  экран пробуждения без счётчика секунд и прогресса.
- Запрос дольше ~90 с: экран пробуждения скрывается, показывается существующий `LoadError` с «Try again», отдельного
  экрана нет.

## 4. Как проверить локально

```bash
docker compose up -d db mail
cd backend && uv run pytest          # test_proxy_secret.py, test_demo.py, test_mail.py, test_cleanup.py
npm run lint && npm run build && npm run test:e2e   # api-boundaries, demo, waking, password-reset
```

e2e генерирует случайный `PROXY_SECRET` на прогон, общий для API и Next (`playwright.config.ts`). Меры и тесты по
каждой угрозе — в [модели угроз](../security/threat-model.md).

## 5. Проверка на проде

Чек-лист — [`docs/deploy.md`](../deploy.md), раздел 8. Проверил координатор 2026-12-16 (`curl` и браузер), сброс пароля —
владелец. `X-Proxy-Secret` из `src/proxy.ts` доходит до API (через сайт `401`, а не `403`), поддельные заголовки IP не действуют.
Доходит ли `X-Client-IP`, то есть различает ли API посетителей по IP, этим не доказано: ожидает проверки со второго IP
(владелец). Если нет — запасной путь из спецификации отдельным PR.

Адрес сайта: https://dronex-app.vercel.app. Адрес API: https://dronex-api-naxe.onrender.com.

| Пункт | Результат |
|---|---|
| Health Check в Render зелёный | ✅ `GET /api/health` → `200 {"ok":true}`; `HEAD` → `403` (ожидаемо, раздел 7 модели угроз) |
| HTTPS, редирект с http; заголовки страниц и API | ✅ `http://` → `308` на `https://`. Страницы: CSP с nonce и `strict-dynamic`, `Strict-Transport-Security: max-age=63072000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`. API через сайт: `Cache-Control: no-store`, `nosniff`, `x-vercel-cache: MISS` |
| Cookie сессии: `Secure`, `HttpOnly`, `SameSite=Lax` | ✅ `dronex_session`: `HttpOnly; Secure; SameSite=lax; Path=/; Max-Age=2592000` |
| Render без секрета → `403`; через сайт поддельные заголовки не помогают | ✅ Render напрямую без секрета и с поддельным `X-Proxy-Secret` → `403` (`/api/shops`). Через сайт поддельный `X-Proxy-Secret` перезаписывается (ответ `401` — нужна сессия, не `403`). Чужой `Origin` на `POST /api/auth/demo` → `403` |
| Лимит входа по IP: 6-я неверная попытка с одного IP, другой IP не задет | Частично, ожидает проверки со второго IP. 6 неверных попыток через сайт, на каждой разные поддельные `X-Client-IP`/`X-Forwarded-For`/`X-Real-IP` → `401×5, 429`: подделка IP не помогает. «Не задевает другой IP» (а значит, и то, что `X-Client-IP` доходит до API) **не проверено**: у координатора один IP, проверка со второго IP — владелец |
| Секрет и адрес API не в клиенте | ✅ В клиентском JS страницы `/sign` нет адреса Render и `x-proxy-secret` |
| «Try demo» в обеих темах; консоль без нарушений CSP | ✅ «Try demo» → `201`, `/home`; трекинг с картой Mapbox (прод-токен с URL restriction) в тёмной и светлой темах, профиль, уведомления. Консоль без нарушений CSP; единственный `401` — проверка сессии до входа. Светлые тайлы в браузерной панели координатора догружались несколько секунд |
| Первый заход после сна: экран пробуждения, затем приложение | ✅ После ~18 мин простоя: «Waking up the server…», меньше чем через 50 с — главная с заказами |
| Сброс пароля для аккаунта владельца | ✅ Письмо Resend пришло, ссылка `#token=` сработала (проверил владелец) |

## 6. Уроки вехи

- **`ip_key` в одном месте.** В первой версии #125 `/64` применялся в `hit` только к правилам `per_ip`, и ключ e-mail+IP
  входа оставался без `/64` (ревью). Перенесено в `client_ip`, тест `test_ipv6_email_ip_key_grouped_by_64`.
- **Resend и `User-Agent`.** Cloudflare перед Resend блокирует `Python-urllib`, поэтому у запроса свой `User-Agent`
  (`test_resend_http_request`).
- **Neon: прямое подключение.** Режим транзакций пулера (`-pooler`) ломает подготовленные запросы asyncpg;
  `DATABASE_URL` — со схемой `postgresql+asyncpg://` и `?ssl=require` без `channel_binding` (`docs/deploy.md`, раздел 2).
- **503 в тестах.** С повтором `GET` при 503 старые тесты, имитировавшие сбой статусом 503, переведены на 500 (#126).
- **Нестабильный возврат фокуса** (#128): фокус возвращался через один кадр, а «Try demo» иногда ещё была `disabled`.
  Теперь попытки до ~0,5 с, и фокус не перехватывается, если его уже поставили на другой элемент.
- **Образ не запускали до прода** (#130): `envfile.env_path` падал в Docker на пути `/app` (у него один родитель), а тесты
  шли из рабочей копии и образ не собирали. Урок: QA выкладки сам собирает и стартует образ — `docker build` и
  `./start-prod.sh` на чистой базе.
- **Пароль базы в логе.** `DATABASE_URL` с `%40` вместо `@` перед хостом уронил старт, и `ValueError` SQLAlchemy процитировал
  строку вместе с паролем в лог Render. Теперь `app/db.py::parse_db_url` отвечает `DATABASE_URL is not a valid database URL`
  без исходной ошибки (`test_db_url.py::test_bad_url_error_hides_password`), а `docs/deploy.md` (шаг 2) объясняет, где
  `%40` нужен. После инцидента пароль следует сменить (`docs/deploy.md`, «Откат»).

## 7. Передаётся дальше / Отложено

Нит-замечания ревью, не исправленные в M3b:
- `prefers-reduced-motion` только замедляет спиннер экрана пробуждения, а не останавливает его.
- Порталы, открытые во время экрана пробуждения, не получают `inert`: `inert` ставится только на содержимое `body`.
- `tsc` ругается на `public/logo.png`.
- Нет unit-теста на повтор `GET` в `src/api/http.ts` (поведение покрыто e2e `waking.spec.ts`).
- `password-reset.spec.ts` нестабилен под нагрузкой: поле заполняется до гидрации.

Остальное:
- Лимит входа «не задевает другой IP» и доставка `X-Client-IP` до API на проде ожидают проверки со второго IP (владелец).
- Расписание чистки: cron на Render Free нет. Чистка идёт при старте API (после каждого сна) и перед новым демо (M7).
- Остаточные риски M3b (общий `PROXY_SECRET` в двух панелях, доверие к `x-real-ip`, потолок демо, второй демо-аккаунт
  после «Try again», `HEAD /api/health` → 403) — [модель угроз](../security/threat-model.md), раздел 7.
- Отложенное из M3 — [`m3.md`](m3.md), раздел 7.
