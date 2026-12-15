# Выкладка Dronex (Vercel + Render + Neon)

Только имена переменных и где их взять. Значения — в панелях хостингов, не в репозитории, не в чате.
Аккаунты и секреты создаёт владелец. Схема: браузер → Vercel (Next, `src/proxy.ts`) → Render (API, `backend/`) → Neon (Postgres).
API принимает запросы только с общим `PROXY_SECRET`; адрес Render напрямую отвечает `403`.

## 1. Секрет прокси

`openssl rand -hex 32` — одно значение. Его вписывают в Render и в Vercel под именем `PROXY_SECRET` (должны совпадать).

## 2. Neon (база)

1. Создать проект (регион ближе к Render).
2. Connection Details → **Direct connection** (хост без `-pooler`: режим транзакций пулера ломает подготовленные запросы asyncpg).
3. Из строки `postgresql://USER:PASSWORD@HOST/DB?sslmode=require&channel_binding=require` собрать `DATABASE_URL`:
   схема `postgresql+asyncpg://`, параметры — только `?ssl=require` (без `sslmode` и `channel_binding`):
   `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require`. Спецсимволы пароля кодируются (`@` → `%40`).
   Разбор такой строки проверяет `backend/tests/test_db_url.py`.

## 3. Resend (почта)

Создать API-ключ → `RESEND_API_KEY`. Без своего домена `MAIL_FROM` = `Dronex <onboarding@resend.dev>`, и письма уходят
только на адрес владельца аккаунта Resend (посетителям не придут). Render Free блокирует SMTP, поэтому API шлёт письма по HTTP.

## 4. Render (API)

New → Web Service из репозитория, Runtime **Docker**, Dockerfile `backend/Dockerfile`, контекст `backend`, ветка `main`, автодеплой.

- **Docker Command**: `./start-prod.sh` (миграции, сид магазинов и промо без демо-пользователя, uvicorn на `$PORT`).
- **Health Check Path**: `/api/health`. Render ходит на него методом `GET` (HTTP-проверки — GET-запросы; документация
  Render, «Health checks»), поэтому `HEAD` (он вернёт 403 без секрета) не нужен.
- Переменные окружения:
  - `DATABASE_URL` — из шага 2
  - `PROXY_SECRET` — из шага 1
  - `APP_URL` и `ALLOWED_ORIGINS` — `https://<проект>.vercel.app`
  - `SESSION_COOKIE_SECURE` — `true`
  - `RESEND_API_KEY`, `MAIL_FROM` — из шага 3
  - `DEMO_PASSWORD` **не задавать** (демо-пользователь Julia на проде не создаётся)
- Free-сервис засыпает через 15 минут; первый запрос после сна ~1 минуту (сайт покажет экран пробуждения).

## 5. Vercel (сайт)

New Project из репозитория, ветка `main`. Settings → Git: **выключить превью-деплои** (только Production; у превью другой
адрес — проверка Origin отклонит вход, а с общими переменными они ходили бы в прод). Переменные (Production):

- `API_URL` — адрес Render (`https://<сервис>.onrender.com`)
- `PROXY_SECRET` — тот же, что в Render
- `NEXT_PUBLIC_MAPBOX_TOKEN` — публичный токен Mapbox

## 6. Mapbox

В кабинете Mapbox у токена задать **URL restrictions**: адрес сайта `https://<проект>.vercel.app`. Токен виден в браузере,
ограничение по URL — его защита.

## 7. Откат

- Vercel: Deployments → предыдущий успешный деплой → Promote to Production (Instant Rollback).
- Render: Events/Deploys → предыдущий деплой → Rollback. Миграции назад не откатываются: несовместимую миграцию
  не выкладывать без плана отката.

## 8. Проверка на проде

- HTTPS, редирект с http; заголовки страниц (CSP с nonce, HSTS, nosniff, Referrer-Policy, Permissions-Policy) и API (`no-store`, `nosniff`).
- Cookie сессии: `Secure`, `HttpOnly`, `SameSite=Lax`.
- `curl` на адрес Render без секрета → `403`; `GET /api/health` без секрета → `200`. Через сайт поддельный `X-Client-IP` IP не меняет.
- Лимит входа по IP срабатывает на 6-й неверной попытке с одного IP и не задевает другой IP (второе устройство или сеть).
- «Try demo» в обеих темах: заказы, трекинг с картой Mapbox, профиль, уведомления; консоль без нарушений CSP.
- Первый заход после сна: экран пробуждения, затем приложение.
- Сброс пароля для аккаунта владельца: письмо Resend приходит, ссылка `#token=` работает.
