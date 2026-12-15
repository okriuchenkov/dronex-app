# Передача знаний: веха M2b (аккаунт)

Состояние на 2026-12-15, `main` = `c9dfe80`. Спецификация — [`docs/spec/2026-12-15-m2b-account-design.md`](../spec/2026-12-15-m2b-account-design.md),
план — [`docs/plans/2026-12-15-m2b-account.md`](../plans/2026-12-15-m2b-account.md), макеты — [`docs/design/m2b-account/`](../design/m2b-account/),
предыдущая веха — [`m2.md`](m2.md).

Зачем: закрыть три слабых места входа из M2 до вехи безопасности M3 — заглушку сброса пароля, копящиеся сессии и смену
e-mail без пароля.

## 1. Что сделано (задачи #85–#89)

| Задача | PR | Итог |
|---|---|---|
| #85 M2b.1 | #91 | Отправка писем по SMTP (`app/mail.py`), Mailpit в `docker compose`, настройки `SMTP_*`, `MAIL_FROM`, `APP_URL` |
| #86 M2b.2 🔒 | #92 | Сброс пароля: таблица `password_resets` (миграция `0002`), `POST /api/auth/password-reset` и `/confirm`, лимит писем |
| #87 M2b.3 🔒 | #93 | Вход удаляет истёкшие сессии пользователя; смена e-mail только с текущим паролем, остальные сессии закрываются |
| #88 M2b.4 | #90 | Макеты «New password», «неверная ссылка», поле «Current password» (утверждены владельцем как есть) |
| #89 M2b.5 | #94 | Экран `/restore/new`, поле в профиле, e2e полного пути через Mailpit, документация |

Итог: pytest 110, e2e 186 — зелёные.

## 2. Как это работает

**Письма.** `app.mail.send(to, subject, text)` — синхронная, `smtplib` + `EmailMessage`, таймаут 10 с. Ошибка SMTP не
бросается: в лог только `mail to <домен> failed: <тип>`. Адрес сервера — из настроек: по умолчанию Mailpit
(`localhost:1025`), в реальной работе — Resend. Новых пакетов нет.

**Сброс пароля** (`app/routers/password_reset.py`):
1. `POST /api/auth/password-reset {email}` → всегда `202` с пустым телом. Вся работа (поиск пользователя, лимит, запись,
   письмо) идёт в фоне после ответа — так время ответа не выдаёт, есть ли аккаунт.
2. Фон: своя сессия БД, пользователь блокируется `FOR NO KEY UPDATE` (гонка лимита закрыта, вход и заказы не ждут),
   лимит — не чаще 1 письма в 60 с и не больше 5 за час. Блокировка снимается до отправки письма.
3. Токен `secrets.token_urlsafe(32)`, в базе — только sha256. Письмо: тема `Reset your Dronex password`, ссылка
   `{APP_URL}/restore/new?token=…`, срок 30 минут. *(С M3 — `/restore/new#token=…`, см. [`m3.md`](m3.md).)*
4. `POST /api/auth/password-reset/confirm {token, password}` → действует только самая новая неиспользованная ссылка
   пользователя (строка блокируется, гонка двух подтверждений — один 200). Успех: новый пароль, все ссылки погашены,
   все сессии удалены, новая сессия → `200 {email, name}`. Иначе — `400 This link is invalid or expired`. Короткий пароль
   → `422` на `password`, ссылка остаётся рабочей.

**Сессии.** `start_session` удаляет истёкшие сессии этого пользователя. `app.auth.drop_sessions(db, user_id, keep=None)`
удаляет сессии пользователя, кроме сессии из cookie `keep`; не коммитит.

**Смена e-mail.** `PATCH /api/me` принимает `currentPassword`. Если нормализованный e-mail другой: пароль проверяется
раньше занятости адреса (`400 Wrong password` на `currentPassword`, ничего не сохраняется), при успехе закрываются все
сессии, кроме текущей. Тот же адрес в другом регистре или с пробелами — не смена.

**Фронтенд.**
- `/restore/new` (`src/app/restore/new/page.tsx`): токен читается из адреса и сразу убирается (`history.replaceState`);
  для пути задан `Referrer-Policy: no-referrer` в `next.config.js` *(с M3 — в `src/proxy.ts`)*. Нет токена или ответ 400 —
  экран «This link is invalid or expired» с подписью «Password recovery links work once and for 30 minutes.» и ссылкой
  «Request a new link».
- Профиль: поле «Current password» появляется только при изменённом e-mail; ошибка — под полем.
- Клиент: `confirmPasswordReset(token, password)`, `updateMe({ name?, email?, currentPassword? })`.
- `PasswordField` принимает `placeholder`.

## 3. Как запустить

```bash
docker compose up -d                 # db + api + mail (Mailpit); после смены compose — docker compose up -d api
npm run dev                          # http://localhost:3000
```

Письма локально — в ящике Mailpit: http://localhost:8025.

**Настоящая почта через Resend.** Без своего домена Resend шлёт только на e-mail владельца аккаунта Resend — для демо
этого достаточно (решение владельца). В `backend/.env` (имена — в `backend/.env.example`): `SMTP_HOST=smtp.resend.com`,
`SMTP_PORT=587`, `SMTP_USER=resend`, `SMTP_PASSWORD=<ключ API Resend>`, `SMTP_STARTTLS=true`; затем `docker compose up -d api`.
Для демо на Vercel — `APP_URL` с адресом сайта.

## 4. Как проверить

```bash
docker compose up -d db mail
cd backend && uv run pytest          # письма подменяются фикстурой outbox — в сеть ничего не уходит
npm run lint && npm run build && npm run test:e2e   # e2e читают письма из Mailpit (readMail в tests/helpers.ts)
```

API, который поднимает Playwright, всегда шлёт в Mailpit: `playwright.config.ts` задаёт ему `SMTP_*` и `APP_URL`, так что
ключ Resend из `backend/.env` в тесты не попадает.

**Живая проверка API агентами** — только тем же способом, что Playwright, адрес базы не печатается:
`tests/e2e/e2e_db.py setup`, затем `DATABASE_URL="$(… e2e_db.py url)" uvicorn … --no-proxy-headers` (с M3 обязательно:
иначе uvicorn берёт IP из `X-Forwarded-For` и лимиты попыток обходятся), в конце `e2e_db.py drop`.
Тестовые адреса — `@example.org`.

## 5. Уроки вехи

- Не `git commit -a` в основной копии: у владельца бывают свои локальные правки (так в main попала правка
  `.claude/settings.json` — владелец её оставил: `gh pr merge` теперь без подтверждения).
- Агенты не пересоздают контейнеры владельца: Mailpit запускал координатор, `api` пересоздаёт владелец.
- Отправку писем в коде вызывать через модуль (`mail.send`) — иначе подмена в тестах не срабатывает.
- Сквозной e2e `journey` трижды падал под нагрузкой и проходил при повторе — разбирается отдельно перед M3.

## 6. Отложено (M3 и позже)

Что закрыто в M3 — [`m3.md`](m3.md).

- ~~Перебор пароля на входе и в `PATCH /api/me` не ограничен~~ — закрыто в M3 (#99, лимиты попыток).
- ~~Токен сброса остаётся в журнале запросов Next при первом открытии ссылки~~ — закрыто в M3 (#101, `#token=`).
- ~~Старые строки `password_resets` не удаляются~~ — закрыто в M3 (#103, `app/cleanup.py`).
- ~~Скриншот пустой формы «New password» в e2e снимается после ошибки~~ — исправлено в M3 (PR #109).
- Подтверждение e-mail при регистрации и нового e-mail письмом, смена пароля из профиля — не делались.
- Остальное отложенное из M2 — [`m2.md`](m2.md), раздел 6.
