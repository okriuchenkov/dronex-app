# Модель угроз Dronex

Состояние на 2026-12-15, после вехи M3 «Безопасность» ([спецификация](../spec/2026-12-15-m3-security-design.md),
[план](../plans/2026-12-15-m3-security.md), [handover](../handover/m3.md)). Приложение запускается локально, деплоя пока
нет: то, что видно только на HTTPS и за прокси хостинга, помечено как задача вехи «Деплой».

Пути ниже даны от корня репозитория. Тесты: pytest лежат в `backend/tests/`, e2e в `tests/e2e/`, unit в `tests/unit/`.

## 1. Активы

| Актив | Где | Чем ценен |
|---|---|---|
| Аккаунты: e-mail, имя, хеш пароля | `users` (`backend/app/models.py`) | Вход от чужого имени, перечень зарегистрированных адресов |
| Сессии | cookie `dronex_session` (HttpOnly), в БД только sha256 токена (`auth_sessions`) | Кража даёт полный доступ к аккаунту на 30 дней |
| Ссылки сброса пароля | письмо, в БД только sha256 (`password_resets`) | Захват аккаунта в течение 30 минут |
| Данные карт | `cards`: только brand, last4, exp, holder. Номера и CVV API не принимает | Немного: этих полей не хватает для платежа |
| Заказы и адреса доставки | `orders`, история, уведомления | Персональные данные: где человек живёт и что заказывает |
| Ключи | SMTP-ключ Resend и `DATABASE_URL` в `backend/.env`, публичный токен Mapbox в `.env.local` | См. раздел 5 |
| Таблица попыток | `attempts`: `sha256(kind\|ключ)` вместо IP и e-mail | Восстановимые IP и e-mail, см. остаточные риски |

## 2. Участники

- **Аноним.** Видит страницы входа, регистрации и сброса, может вызывать любой `/api/*`, в том числе curl-ом без браузера.
- **Пользователь.** Действует со своей сессией в своём аккаунте.
- **Чужой пользователь.** Тоже вошёл, но пытается прочитать или изменить чужие заказы и карты (IDOR) или заблокировать
  жертве вход.
- **Чужой сайт в браузере жертвы.** Пробует CSRF, встраивание во фрейм, кражу через Referer.
- **Владелец хостинга и журналов.** Видит адреса запросов и журналы Next и API, а также переменные окружения на хостинге.
- **Соседи по сети (локально).** Порты compose опубликованы на всех интерфейсах, см. остаточные риски.

## 3. Точки входа

| Вход | Где | Защита на входе |
|---|---|---|
| Страницы Next | `src/app/**/page.tsx`, через `src/proxy.ts` | CSP с nonce и заголовки страниц |
| `/api/*` через rewrite Next | `next.config.js` (`API_URL`) → FastAPI | Middleware `_Boundaries` в `backend/app/errors.py`, сессия, лимиты попыток |
| `/api/*` напрямую на :8000 | `docker-compose.yml` (порт 8000) | То же, что через Next: проверки живут в API, а не в Next |
| Письма | `backend/app/mail.py`, ссылка сброса `/restore/new#token=…` | Токен во фрагменте, одноразовый, действует 30 минут |
| Старт API | `backend/app/main.py` (`lifespan`) | Чистка старых записей, `cleanup.run_safely` |

## 4. Угрозы (STRIDE) и меры

Каждая мера указана со ссылкой на код и тест. В e2e проверки выполняются в обеих темах.

### S: подмена (Spoofing)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Перебор пароля на входе | Неудачные попытки: e-mail+IP 5/15 мин, IP 30/15 мин, e-mail 30/час; при превышении `429` и `Retry-After` | `backend/app/routers/auth.py` (`LOGIN_*`), `backend/app/limits.py` (`hit`, `forgive`) | `test_limits.py::test_login_limit_per_email_and_ip`, `test_login_limit_per_email_across_ips`, `test_window_slides`, `test_success_does_not_count`; e2e `auth.spec.ts` («Too many attempts…») |
| Обход лимита параллельными запросами | Проверка и запись в одной транзакции под `pg_advisory_xact_lock`. Попытка записывается до проверки пароля и удаляется при успехе | `limits.py::hit` | `test_limits.py::test_parallel_wrong_logins` (20 одновременных, до Argon2 доходят ровно 5) |
| Подделка IP через `X-Forwarded-For` | uvicorn работает с `--no-proxy-headers`, IP берётся из адреса соединения, заголовок нигде не читается | `limits.py::client_ip`, `docker-compose.yml`, `backend/Dockerfile`, `playwright.config.ts` | `test_limits.py::test_forged_forwarded_for_ignored` |
| Попытки, записанные на чужой IP (поле «e-mail» равно IP) | У каждого правила свой `kind`, ключ e-mail+IP — однозначный `json.dumps([email, ip])` | `routers/auth.py`, `limits.py` | `test_limits.py::test_login_email_cannot_charge_an_ip` |
| Перебор текущего пароля при смене e-mail | 5 неудачных за 15 минут на пользователя | `backend/app/routers/me.py` (`CURRENT_PASSWORD`) | `test_limits.py::test_current_password_limit`; `test_me.py::test_email_change_needs_current_password` |
| Перебор токена сброса | 20 неудачных подтверждений за 15 минут с IP; токен `token_urlsafe(32)`; действует только самая новая ссылка, 30 минут, один раз | `backend/app/routers/password_reset.py` | `test_limits.py::test_reset_confirm_limit`; `test_password_reset.py::test_token_works_once`, `test_only_newest_token_works`, `test_token_expires_after_30_minutes` |
| Кража или подделка сессии | Токен случайный, в БД только sha256, cookie HttpOnly и `SameSite=Lax`, срок 30 дней | `backend/app/auth.py` (`start_session`, `current_user`) | `test_auth.py::test_cookie_flags_and_token_stored_hashed`, `test_forged_cookie_is_401`, `test_expired_session_is_401_and_deleted` |
| Хранение паролей | Argon2id; для неизвестного e-mail проверяется фиктивный хеш | `auth.py` (`hasher`, `_DUMMY_HASH`) | `test_auth.py::test_password_never_stored_plain`, `test_wrong_password_and_unknown_email_look_the_same` |
| Массовая регистрация | 10 в час с IP | `routers/auth.py` (`REGISTER`) | `test_limits.py::test_register_limit_per_ip` |

### T: изменение данных (Tampering)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| CSRF: изменяющий запрос с чужого сайта | Cookie `SameSite=Lax`; `POST/PATCH/PUT/DELETE` с `Origin` не из `ALLOWED_ORIGINS` (по умолчанию origin `APP_URL`) получает `403 Forbidden origin`; тело только `application/json` (`415`) | `backend/app/errors.py` (`_Boundaries`, `_allowed_origins`), `settings.py` (`allowed_origins`) | `test_boundaries.py::test_foreign_origin_rejected`, `test_allowed_origins_list`, `test_origins_case_insensitive`; `test_auth.py::test_mutation_requires_json`; e2e `api-boundaries.spec.ts` (через прокси Next) |
| Подмена цены, статуса или суммы заказа клиентом | Сервер сам считает цену и сумму к оплате, поля клиента игнорируются | `backend/app/routers/orders.py` | `test_orders.py::test_quote_equals_create_and_ignores_client_price`; `test_pay.py::test_pay_starts_flight_and_ignores_client_fields` |
| Двойная оплата и повтор промокода в гонке | Заказ блокируется на время оплаты (`FOR UPDATE`), повтор — `409` | `backend/app/routers/orders.py` (`/pay`) | `test_pay.py::test_two_concurrent_payments_one_wins`, `test_one_promo_on_two_orders_concurrently` |
| XSS: внедрённый скрипт | Строгая CSP: `script-src 'self' 'nonce-…' 'strict-dynamic'`, в production без `'unsafe-inline'` и `'unsafe-eval'`; nonce новый на каждый запрос; React экранирует вывод; единственный inline-скрипт (тема) получает nonce | `src/proxy.ts`, `src/lib/csp.ts`, `src/app/layout.tsx` | `tests/unit/csp.spec.ts`; e2e `security-headers.spec.ts` (nonce разный и стоит на скрипте темы); e2e `screens.spec.ts` (в консоли нет нарушений CSP ни на одном экране) |
| Clickjacking | `frame-ancestors 'none'` | `src/lib/csp.ts` | `tests/unit/csp.spec.ts` («mapbox and framing») |
| Подмена `<base>`, отправка форм наружу, плагины | `base-uri 'none'`, `form-action 'self'`, `object-src 'none'` | `src/lib/csp.ts` | `tests/unit/csp.spec.ts` |

### R: отказ от действий (Repudiation)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Нет следа, кто что сделал | Журнал аудита не ведётся. Есть журнал запросов uvicorn и Next, `paid_at` у заказов, уведомления по статусам | — | — |

Это осознанно: денег пока нет. Журнал аудита нужен с M4 (Stripe), см. раздел 8.

### I: раскрытие информации (Information disclosure)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Перечисление аккаунтов через вход | Одинаковый `401` и одинаковое время (фиктивный хеш). Сверх лимита ответ `429` тоже одинаков, пароль не проверяется | `routers/auth.py`, `limits.py` | `test_auth.py::test_wrong_password_and_unknown_email_look_the_same`; `test_limits.py::test_login_429_same_for_unknown_email` |
| Перечисление через сброс пароля | Всегда `202`, вся работа в фоне; лимит по IP срабатывает молча | `routers/password_reset.py` | `test_password_reset.py::test_unknown_and_known_email_answer_the_same`; `test_limits.py::test_reset_request_limit_is_silent` |
| Токен сброса в журналах и Referer | Ссылка `/restore/new#token=…`: фрагмент не уходит на сервер. Страница сразу убирает токен из адреса (`history.replaceState`), `Referrer-Policy: no-referrer` | `password_reset.py` (`_send_link`), `src/app/restore/new/page.tsx`, `src/proxy.ts` | `test_password_reset.py::test_letter_has_link_and_ttl`; e2e `password-reset.spec.ts` (ни один запрос не несёт токен ни в URL, ни в `Referer`) |
| Чужие заказы и карты (IDOR) | Все выборки идут по `user_id` текущей сессии, на чужое — `404` | `routers/cards.py::_own`, `routers/orders.py` | `test_cards.py::test_foreign_card_is_404`; `test_orders.py::test_foreign_or_missing_order_is_404`; `test_pay.py::test_card_must_be_own` |
| Номер карты и CVV | API их не принимает, хранятся только brand/last4/exp/holder | `routers/cards.py` (`CardIn`), `routers/orders.py` | `test_cards.py::test_number_and_cvv_never_accepted`; `test_pay.py::test_card_details_are_refused` |
| Кэширование ответов API | На каждом ответе API, включая ошибки, есть `Cache-Control: no-store` и `X-Content-Type-Options: nosniff` | `errors.py::_Boundaries`; для 500 — `errors.py::_crash` | `test_boundaries.py::test_api_headers`, `test_unhandled_error_is_500_json_without_details` |
| Детали ошибок в ответе 500 | `{"message": "Internal server error"}` без текста исключения (traceback уходит только в журнал сервера) | `errors.py::_crash` | `test_boundaries.py::test_unhandled_error_is_500_json_without_details` |
| Пароли и параметры SQL в журналах | Ошибки БД без параметров; почта пишет в журнал только домен получателя; чистка — только счётчики | `auth.py`, `mail.py`, `cleanup.py` (в журнал идёт только словарь счётчиков `removed`) | `test_auth.py::test_db_errors_do_not_leak_parameters`; `test_password_reset.py::test_smtp_failure_still_202`; для чистки отдельного теста нет, мера видна в коде `cleanup.run` |
| Открытые IP и e-mail в таблице попыток | Хранится только `sha256(kind\|ключ)` | `limits.py::hit`, `models.py::Attempt` | `test_limits.py::test_keys_are_hashed` |
| MIME-sniffing, лишние API браузера | Для страниц `nosniff` и `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()` | `src/proxy.ts` | e2e `security-headers.spec.ts` |
| Перехват по http | `Strict-Transport-Security: max-age=63072000; includeSubDomains` в production; флаг `Secure` у cookie задаётся настройкой `SESSION_COOKIE_SECURE` | `src/proxy.ts`, `backend/app/settings.py` | Автотеста нет (e2e идут на `next dev`, где HSTS выключен); в production-сборке проверял вручную QA PR #105 |

### D: отказ в обслуживании (Denial of service)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Большое тело запроса | Больше 16 КБ — `413`: по `Content-Length` сразу, при потоковой передаче поток обрывается на 16 КБ + 1 чанк, в память целиком не читается. Неверный `Content-Length` — `400` | `errors.py::_Boundaries` (`MAX_BODY`, `capped_receive`) | `test_boundaries.py::test_body_over_16kb_with_length`, `test_body_over_16kb_streamed`, `test_body_at_limit_passes`, `test_bad_content_length` |
| Нагрузка Argon2 перебором | Лимит проверяется до поиска пользователя и до Argon2 | `routers/auth.py`, `limits.py` | `test_limits.py::test_login_429_same_for_unknown_email` (сверх лимита Argon2 не вызывается) |
| Спам письмами сброса | Не больше 1 письма в 60 с и 5 в час на пользователя, плюс 10 запросов в час с IP | `routers/password_reset.py` | `test_password_reset.py::test_rate_limit`, `test_concurrent_requests_send_one_letter`; `test_limits.py::test_reset_request_limit_is_silent` |
| Рост таблиц | При старте API удаляются истёкшие сессии, ссылки сброса и попытки старше суток | `backend/app/cleanup.py`, `main.py::lifespan` | `test_cleanup.py::test_cleanup_removes_only_old`, `test_cleanup_runs_on_startup` |

### E: повышение привилегий (Elevation of privilege)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Захват аккаунта сменой e-mail из украденной сессии | Смена e-mail требует текущий пароль, остальные сессии закрываются | `routers/me.py` | `test_me.py::test_email_change_needs_current_password`, `test_email_change_ends_other_sessions` |
| Сохранение доступа после сброса пароля | Сброс удаляет все сессии и гасит все ссылки | `routers/password_reset.py` | `test_password_reset.py::test_confirm_ends_all_old_sessions` |
| Ролей и админки нет | — | — | — |

## 5. Секреты

| Секрет | Где лежит | Кто видит | Как сменить |
|---|---|---|---|
| Пароль PostgreSQL (`POSTGRES_PASSWORD`, `DATABASE_URL`) | `backend/.env` (в `.gitignore`), контейнер `db` | Владелец; процессы с доступом к файлу | Поменять в `backend/.env` и в самой БД (`ALTER USER`), затем `docker compose up -d` |
| Пароль демо-пользователя (`DEMO_PASSWORD`) | `backend/.env` | Владелец и все, кому он его дал (это демо-вход) | Поменять в `backend/.env` и перезапустить API: сид пересоздаёт Julia |
| Ключ API Resend (`SMTP_PASSWORD`) | `backend/.env`; на хостинге — переменные окружения | Владелец, хостинг API | Выпустить новый ключ в Resend, удалить старый, обновить `backend/.env`, `docker compose up -d api` |
| Токен Mapbox (`NEXT_PUBLIC_MAPBOX_TOKEN`) | `.env.local`; на хостинге — переменная сборки (настраивает веха «Деплой») | **Все**: переменная `NEXT_PUBLIC_*` встраивается в клиентский JS и видна в браузере | Новый токен в кабинете Mapbox, старый удалить, пересобрать. Ограничение токена по URL сайта — требование вехи «Деплой» (сейчас не подтверждено) |
| Пароль демо для e2e | `tests/helpers.ts` (`DEMO_PASSWORD`) | Все, кто видит репозиторий | Не секрет: действует только во временной базе `dronex_e2e_<h>`, которую e2e создаёт и удаляет. С боевым демо-паролем совпадать не должен |

В репозитории только `backend/.env.example` и `.env.example` с пустыми значениями. В `.gitignore` есть `.env`, `/backend/.env`
и `.env*.local`. Корневой `.env` добавлен в M3: раньше он не игнорировался.

**Разовый поиск по истории git** (2026-12-15, `git log -p --all`, 157 коммитов, добавленные строки) по шаблонам
`pk.…`, `sk.…`, `sk_/pk_/rk_ live|test`, `whsec_`, `re_…` (Resend), `-----BEGIN … PRIVATE KEY`, `AKIA…`, `gh?_…`, `xox?-…`,
JWT, URL с логином и паролем, присваивания `password/secret/token/api_key = …`. **Утёкших ключей не найдено.** Что совпало:
только тестовые пароли в `backend/tests/` и `tests/e2e/`, пароль демо для e2e (`tests/helpers.ts`, в плане M2 он назван
тестовым значением), пустые значения в `*.env.example` и имена полей и переменных в коде и документах. Файлы `.env`,
`.pem`, `.key` в историю не попадали. Значения в этот документ не выписывались.

## 6. Зависимости

Аудит от 2026-12-15, ничего не обновлялось (обновления делаются только с согласия владельца).

- `npm audit --omit=dev` (npm 11.19.1): **0 уязвимостей** в рантайм-зависимостях.
- `npm audit` вместе с dev-зависимостями: 3 (2 high, 1 moderate). Это `braces` < 3.0.3, `micromatch` < 4.0.8 и
  `picomatch` ≤ 2.3.1 (ReDoS и неверное сопоставление glob). Все три — по цепочке
  `eslint-config-next` → `@next/eslint-plugin-next` → `fast-glob@3.3.1`, работают только в линтере на машине разработчика
  и в сборку не попадают. Исправление есть (`npm audit fix`), но решение об обновлении остаётся за владельцем.
- `uvx pip-audit` 2.10.1 по `uv export --frozen` из `backend/uv.lock`: **No known vulnerabilities found**. Проверены
  28 пакетов рантайма и 38 вместе с dev.

## 7. Остаточные риски

| Риск | Почему остаётся | Что дальше |
|---|---|---|
| Ключи в `attempts` — sha256 без секрета | IPv4 (2³²) перебираются за секунды, e-mail находятся по словарю. Для этого нужен доступ к БД, где и так лежат `users` | HMAC с серверным секретом, если таблица когда-нибудь будет выгружаться отдельно |
| Блокировка входа жертвы | Лимит по e-mail (30 в час с любых IP) позволяет любому заблокировать вход на известный адрес до часа. Сброс пароля при этом работает | Принято спецификацией. Варианты — CAPTCHA или вход по ссылке из письма после лимита (не цели M3) |
| Перебор с множества IP | Ботнет обходит лимиты по IP. На один e-mail сдерживает только правило «30 в час», то есть около 720 паролей в сутки | Сложные пароли, позже — 2FA |
| Локально все браузеры за Next — один IP | Next ходит в API с одного адреса, поэтому лимиты по IP общие для всех локальных пользователей (e2e поднимает их через `RATE_LIMIT_IP_FACTOR=1000`) | Веха «Деплой» заменяет `limits.client_ip` на заголовок прокси, которому доверяют только от самого прокси |
| Запросы без `Origin` проходят | curl и pytest его не шлют. Браузеры шлют `Origin` на любой `POST/PATCH/PUT/DELETE`, поэтому CSRF это не открывает | Нет |
| HSTS отдаётся и по http (`next start` локально) | По http браузеры этот заголовок игнорируют, так что вреда нет. Он заработает только на HTTPS | «Деплой»: проверить на живом адресе, решить про `preload` |
| Cookie без `Secure` локально | `SESSION_COOKIE_SECURE=false` нужен для http://localhost | «Деплой»: `true` на HTTPS |
| `style-src 'unsafe-inline'` | Inline-стили ставят React и Mapbox. Скрипты при этом строгие | Принято спецификацией |
| Публичный токен Mapbox без подтверждённого ограничения по URL | `NEXT_PUBLIC_MAPBOX_TOKEN` виден любому в браузере; без ограничения по URL его можно использовать на чужом сайте за счёт владельца | «Деплой»: ограничить токен URL сайта в кабинете Mapbox |
| CSP с настоящей картой Mapbox не проверена | В e2e токена нет. Разрешения для Mapbox проверены только unit-тестом `buildCsp` | Проверяется координатором на dev и вехой «Деплой» на живом адресе: консоль без нарушений CSP |
| Чистка только при старте API | Если API долго не перезапускается, таблицы растут (медленно: попытки — только на входе и сбросе) | «Деплой»: расписание (cron на хостинге) |
| Порты compose открыты на всех интерфейсах | `5432`, `8000`, `1025`, `8025` доступны из локальной сети. Mailpit (`8025`) показывает письма сброса всем в сети | Локальная разработка. При необходимости привязать к `127.0.0.1:` в `docker-compose.yml` |
| Origin из `ALLOWED_ORIGINS` и `APP_URL` сравнивается строго по схеме, хосту и порту | Регистр не важен (`_allowed_origins()` приводит к нижнему, `test_boundaries.py::test_origins_case_insensitive`), а явный порт по умолчанию (`https://x:443`) или не та схема (`http` вместо `https`) не совпадут с `Origin` браузера: будет 403, утечки нет | «Деплой»: задать origin со схемой сайта и без порта по умолчанию |
| Старая форма ссылки `?token=` ещё принимается | Письма до M3 живут 30 минут | Убрать поддержку `?token=` в следующей вехе |
| Нет журнала аудита | См. «R» | M4 |
| Dev-зависимости с уязвимостями | См. раздел 6 | Обновить с согласия владельца |

## 8. Будущие поверхности

- **M4, Stripe и вебхуки.** Подпись вебхука (`Stripe-Signature`, секрет `whsec_…` только на сервере) проверять до любой
  работы, по сырому телу. Эндпоинт вебхука исключить из проверки `Origin`, а лимит 16 КБ сверить с размером событий.
  Нужна идемпотентность по id события, иначе повтор события даст двойную оплату. Только тестовый режим, пока владелец
  не скажет иначе. Данные карт по-прежнему не хранить: Stripe Elements (тогда `connect-src`, `frame-src` и `script-src`
  для `js.stripe.com` в CSP). Журнал аудита платежей.
- **M4, WebSocket (живая карта).** Проверять `Origin` при рукопожатии (`_Boundaries` пропускает не-HTTP), авторизация по
  cookie, лимит соединений; в CSP `connect-src` — `wss:` своего адреса.
- **M5–M6, LLM и инструменты агента.** Prompt injection через данные пользователя (адреса, имена, заметки) и через
  результаты инструментов. Инструменты агента — только от имени текущего пользователя и с той же проверкой `user_id`,
  что в API (нет IDOR через агента). Изменяющие действия (оплата, отмена) — только с подтверждением пользователя.
  Лимиты на запросы к LLM (стоимость — тоже DoS). В журналах и промптах ни ключей, ни данных карт. Ключ провайдера
  LLM — секрет сервера, добавить его в раздел 5.
