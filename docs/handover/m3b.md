# Передача знаний: веха M3b (деплой)

**Черновик.** Состояние на 2026-12-16: код вехи в `main` (`af72832`), выкладки ещё не было. Раздел 5 «Проверка на проде»
заполняет координатор после выкладки (#122). Спецификация —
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
| #122 M3b.6 🔒 | этот PR (документы) | Модель угроз, README, CLAUDE.md, этот handover. Выкладка (владелец) и проверка на проде (координатор) — впереди |

Проверки, как их сообщили PR (заново в этом PR не запускались, код не менялся): #127 — pytest 163, e2e 211; #126 —
pytest 150, e2e 215; #128 — `waking.spec.ts` и `demo.spec.ts` × 8 повторов, 96 passed.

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

Чек-лист — [`docs/deploy.md`](../deploy.md), раздел 8. Заполняет координатор после выкладки (#122). Первым пунктом —
доходят ли `X-Client-IP` и `X-Proxy-Secret` из `src/proxy.ts` до API. Если нет — запасной путь из спецификации отдельным PR.

Адрес сайта: — (ожидает выкладки). Адрес API: — (ожидает выкладки).

| Пункт | Результат |
|---|---|
| Health Check в Render зелёный | ожидает выкладки |
| HTTPS, редирект с http; заголовки страниц (CSP с nonce, HSTS, nosniff, Referrer-Policy, Permissions-Policy) и API (`no-store`, `nosniff`) | ожидает выкладки |
| Cookie сессии: `Secure`, `HttpOnly`, `SameSite=Lax` | ожидает выкладки |
| `curl` на адрес Render без секрета → `403`; `GET /api/health` без секрета → `200`; через сайт поддельный `X-Client-IP` IP не меняет | ожидает выкладки |
| Лимит входа по IP срабатывает на 6-й неверной попытке с одного IP и не задевает другой IP | ожидает выкладки |
| «Try demo» в обеих темах: заказы, трекинг с картой Mapbox, профиль, уведомления; консоль без нарушений CSP | ожидает выкладки |
| Первый заход после сна: экран пробуждения, затем приложение | ожидает выкладки |
| Сброс пароля для аккаунта владельца: письмо Resend приходит, ссылка `#token=` работает | ожидает выкладки |

После проверки: обновить строку «Демо:» в `README.md`, пункты «проверяется в #122» в модели угроз, отметить M3b ✅ в
`docs/spec/roadmap.md`.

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

## 7. Передаётся дальше / Отложено

Нит-замечания ревью, не исправленные в M3b:
- `prefers-reduced-motion` только замедляет спиннер экрана пробуждения, а не останавливает его.
- Порталы, открытые во время экрана пробуждения, не получают `inert`: `inert` ставится только на содержимое `body`.
- `tsc` ругается на `public/logo.png`.
- Нет unit-теста на повтор `GET` в `src/api/http.ts` (поведение покрыто e2e `waking.spec.ts`).
- `password-reset.spec.ts` нестабилен под нагрузкой: поле заполняется до гидрации.

Остальное:
- Расписание чистки: cron на Render Free нет. Чистка идёт при старте API (после каждого сна) и перед новым демо (M7).
- Остаточные риски M3b (общий `PROXY_SECRET` в двух панелях, доверие к `x-real-ip`, потолок демо, второй демо-аккаунт
  после «Try again», `HEAD /api/health` → 403) — [модель угроз](../security/threat-model.md), раздел 7.
- Отложенное из M3 — [`m3.md`](m3.md), раздел 7.
