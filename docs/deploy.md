# Выкладка Dronex (Vercel + Render + Neon)

Только имена переменных и где их взять. Значения — в панелях хостингов, не в репозитории, не в чате.
Аккаунты и секреты создаёт владелец. Схема: браузер → Vercel (Next, `src/proxy.ts`) → Render (API, `backend/`) → Neon (Postgres).
API принимает запросы только с общим `PROXY_SECRET`; адрес Render напрямую отвечает `403`.

## 1. Секрет прокси

`openssl rand -hex 32` — одно значение. Его вписывают в Render и в Vercel под именем `PROXY_SECRET` (должны совпадать).

## Порядок шагов (адреса зависят друг от друга)

1. Сгенерировать `PROXY_SECRET` (шаг 1) и сохранить: он понадобится в Render и в Vercel.
2. Neon (шаг 2) → строка `DATABASE_URL`.
3. Vercel: создать проект (шаг 5), **не** вписывая `API_URL` пока нет Render. Взять точный адрес сайта: Project → Settings → Domains
   (например `https://<проект>.vercel.app`; если имя проекта занято, Vercel добавит суффикс, `https://<проект>-<суффикс>.vercel.app`).
   Нужен именно тот адрес, что показан в Domains, без `/` в конце и без порта.
4. Mapbox (шаг 6): создать отдельный публичный токен для прода с URL restrictions на этот точный адрес.
5. Resend (шаг 3) → ключ.
6. Render (шаг 4): `APP_URL` и `ALLOWED_ORIGINS` = `https://<точный-адрес>` из шага 3. Дождаться деплоя, взять адрес Render.
7. Vercel: вписать `API_URL` = адрес Render, `PROXY_SECRET`, `NEXT_PUBLIC_MAPBOX_TOKEN` (прод-токен из шага 4) → **Redeploy**.
   `NEXT_PUBLIC_MAPBOX_TOKEN` встраивается в сайт при сборке, поэтому после **любого** изменения переменных Vercel нужен Redeploy
   (Deployments → последний → ⋯ → Redeploy).
8. Проверка (шаг 8).

## 2. Neon (база)

1. Создать проект (регион ближе к Render).
2. Connection Details → **Direct connection** (хост без `-pooler`: режим транзакций пулера ломает подготовленные запросы asyncpg).
3. Из строки `postgresql://USER:PASSWORD@HOST/DB?sslmode=require&channel_binding=require` собрать `DATABASE_URL`:
   схема `postgresql+asyncpg://`, параметры — только `?ssl=require` (без `sslmode` и `channel_binding`):
   `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require`. Знак `@` между паролем и хостом **остаётся как есть**.
   `%40` пишут только вместо `@` *внутри самого пароля*; в паролях Neon его нет, поэтому проще всего скопировать строку
   из Connect целиком и заменить в ней только схему и параметры.
   Разбор такой строки проверяет `backend/tests/test_db_url.py`. Если строка не разбирается, API падает при старте
   с `DATABASE_URL is not a valid database URL` (без текста строки, чтобы пароль не попал в лог Render).

## 3. Resend (почта)

Создать API-ключ → `RESEND_API_KEY`. **Задаётся только в Render**, не в локальном `backend/.env`: иначе локальные запуски и e2e
пойдут в настоящий Resend мимо Mailpit. Без своего домена `MAIL_FROM` = `Dronex <onboarding@resend.dev>`, и письма уходят
только на адрес владельца аккаунта Resend (посетителям не придут). Render Free блокирует SMTP, поэтому API шлёт письма по HTTP
(с собственным `User-Agent`: Cloudflare перед Resend блокирует `Python-urllib`).

## 3a. plata by mono (оплата, тестовый режим)

Тестовый токен владелец берёт на https://api.monobank.ua/ (вход по QR из приложения monobank, без ФОП) — это `MONO_TOKEN`.
**Задаётся только в Render** и при желании в локальном `backend/.env` (локально вебхук mono до `localhost` не дойдёт, оплату
подтвердят проверка статуса со страницы возврата и сверка раз в минуту). В pytest и e2e токен владельца не используется: pytest
подменяет mono, e2e ходит в заменитель `tests/e2e/mono_stub.py`. Без `MONO_TOKEN` API стартует, а оплата через mono отвечает `503`
(имитация сохранённой картой работает). Сумма в mono — гривна по курсу `MONO_UAH_PER_USD` (по умолчанию 41.5).
Тестовая карта: любой номер, верный по алгоритму Луна (например `4242 4242 4242 4242`), любые срок и CVV
(https://monobank.ua/api-docs/acquiring/dev/test).

## 4. Render (API)

New → Web Service из репозитория, Language **Docker**, Root Directory `backend` (тогда Dockerfile Path `./Dockerfile`, Docker Build Context Directory `.`), ветка `main`, автодеплой.

- **Docker Command**: `./start-prod.sh` (миграции, сид магазинов и промо без демо-пользователя, uvicorn на `$PORT`). Проверено на проде 2026-12-16.
- **Health Check Path**: `/api/health`. Render ходит на него методом `GET` (документация Render, «Health checks»), поэтому
  `HEAD` (он вернёт 403 без секрета) не нужен.
- Переменные окружения:
  - `DATABASE_URL` — из шага 2
  - `PROXY_SECRET` — из шага 1
  - `APP_URL` и `ALLOWED_ORIGINS` — `https://<точный-адрес из Vercel → Domains>`, без `/` в конце и без порта
  - `SESSION_COOKIE_SECURE` — `true`
  - `RESEND_API_KEY`, `MAIL_FROM` — из шага 3
  - `MONO_TOKEN` (секрет) и, если нужен другой курс, `MONO_UAH_PER_USD` (по умолчанию 41.5) — из шага 3a
  - `PUBLIC_WS_URL` — `wss://<тот же хост, что API_URL в Vercel>/ws`, например `wss://dronex-api-naxe.onrender.com/ws`. Без неё
    API отдаёт браузеру `ws://localhost:8000/ws`, и живая карта не подключится. Хост должен совпадать с `API_URL`: CSP
    `connect-src` (`src/lib/csp.ts`) строится из `API_URL`, и сокет на другой хост браузер заблокирует
  - `DEMO_PASSWORD` **не задавать** (демо-пользователь Julia на проде не создаётся)
- Free-сервис засыпает через 15 минут; первый запрос после сна ~1 минуту (сайт покажет экран пробуждения).

## 5. Vercel (сайт)

New Project из репозитория, ветка `main`. Превью-деплои **выключить** (только Production; у превью другой адрес — проверка
Origin отклонит вход, а с общими переменными они ходили бы в прод): Settings → Git. Если переключателя нет — Settings → Git →
**Ignored Build Step**, команда `[ "$VERCEL_GIT_COMMIT_REF" != "main" ]` (exit 0 пропускает сборку, если ветка не `main`).
**Не** `[ "$VERCEL_ENV" != "production" ]`: с ней Vercel отменял и production-сборки:
с #131 по #147 сайт не обновлялся (статус «Canceled by Ignored Build Step»).
Как заметить: Deployments — у свежего коммита `main` нет production-деплоя или он «Canceled»; тот же статус виден у коммита
в GitHub. После слияния в `main` стоит убедиться, что появился деплой «Ready».
Переменные (Production):

- `API_URL` — адрес Render (`https://<сервис>.onrender.com`)
- `PROXY_SECRET` — тот же, что в Render
- `NEXT_PUBLIC_MAPBOX_TOKEN` — публичный токен Mapbox

После любого изменения переменных — **Redeploy**.

## 6. Mapbox

Создать **отдельный публичный токен для прода** (Access tokens → Create a token) с **URL restrictions** на точный адрес сайта
`https://<точный-адрес>`; его вписывают в Vercel как `NEXT_PUBLIC_MAPBOX_TOKEN`. Токен из локального `.env.local` не ограничивать:
иначе карта на localhost перестанет работать. Токен виден в браузере, ограничение по URL — его защита.

## 7. Откат

- Vercel: Deployments → предыдущий успешный деплой → Promote to Production (Instant Rollback).
- Render: Events/Deploys → предыдущий деплой → Rollback. Миграции назад не откатываются: несовместимую миграцию
  не выкладывать без плана отката.
- Пароль базы попал в лог или чат: Neon → Roles → роль базы → Reset password, собрать новый `DATABASE_URL` (шаг 2)
  и вписать его в Render (сохранить с деплоем: «Save and deploy»). Старый пароль после сброса не действует.

## 8. Проверка на проде

- Health Check в Render зелёный.
- HTTPS, редирект с http; заголовки страниц (CSP с nonce, HSTS, nosniff, Referrer-Policy, Permissions-Policy) и API (`no-store`, `nosniff`).
- Cookie сессии: `Secure`, `HttpOnly`, `SameSite=Lax`.
- `curl` на адрес Render без секрета → `403`; `GET /api/health` без секрета → `200`. Через сайт поддельный `X-Client-IP` IP не меняет.
- Лимит входа по IP срабатывает на 6-й неверной попытке с одного IP и не задевает другой IP (второе устройство или сеть).
- «Try demo» в обеих темах: заказы, трекинг с картой Mapbox, профиль, уведомления; консоль без нарушений CSP.
- Первый заход после сна: экран пробуждения, затем приложение.
- Сброс пароля для аккаунта владельца: письмо Resend приходит, ссылка `#token=` работает.
- Оплата через mono тестовой картой: «Pay» → страница mono → возврат на `/order/<id>/paid`; заказ оплачен **по вебхуку**,
  пришедшему через сайт (`<сайт>/api/payments/mono/webhook`): в логе Render нет `400`, `413` и `415` на этот путь (`400` =
  подпись не сошлась, то есть прокси Vercel изменил тело — проверить первым; `415` = потерян `Content-Type: application/json`;
  `413` = тело больше 16 КБ, лимит `app/errors.py`). Повторный «Pay» до оплаты — та же страница mono.
- Отмена такого заказа в первые 30 с: «Cancelling» → «Cancelled», в истории транзакций возврат `success`.
- В логах Render нет `MONO_TOKEN` и тел вебхуков; без `MONO_TOKEN` сервис стартует.
- Проверка M4 (2026-12-16, сайт `cabaae1`): CSP `connect-src` страницы содержит `wss://<хост API>`; `/ws` без пропуска, с чужого
  `Origin` и с повторно использованным пропуском → `403`; с пропуском и подпиской на заказ в полёте приходят `tick` (раз в секунду);
  вебхук с поддельной подписью через сайт → `400`, Render напрямую → `403`; «Try demo» → заказы с `uahPerUsd` 41.5 и история
  транзакций; шторка «Pay in UAH» показывает ту же сумму, что и счёт на странице mono; после отмены с возвратом оплата в истории получает «Refunded», а не «Pending» (#148, исправлено в #150); тост доставки на другом экране; обе темы.
- Лимит `/ws` на IP при поддельном `X-Forwarded-For` (проверено 2026-12-16): 5 пользователей × 5 соединений с одного IP, у каждого
  свой поддельный заголовок → открывается 20 из 25, остальные `403`. Клиентский `CF-Connecting-IP` отклоняется (`403`). Защита
  держится на Cloudflare перед Render: при смене хостинга повторить.
