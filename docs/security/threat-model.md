# Модель угроз Dronex

Состояние на 2026-12-16 (дополнено вехой M4 «Real-time и платежи», [handover](../handover/m4.md)): вехи M3 «Безопасность» ([спецификация](../spec/2026-12-15-m3-security-design.md),
[план](../plans/2026-12-15-m3-security.md), [handover](../handover/m3.md)) и M3b «Деплой»
([спецификация](../spec/2026-12-15-m3b-deploy-design.md), [план](../plans/2026-12-15-m3b-deploy.md),
[handover](../handover/m3b.md)), а также M4 «Real-time и платежи» ([спецификация](../spec/2026-12-16-m4-realtime-payments-design.md),
[план](../plans/2026-12-16-m4-realtime-payments.md)): WebSocket и оплата через plata by mono. Код M3b и M4 в `main`; схема на проде: браузер → Vercel (Next, `src/proxy.ts`) → Render (API)
→ Neon (PostgreSQL), инструкция — [`docs/deploy.md`](../deploy.md). Выложено: сайт https://dronex-app.vercel.app,
API https://dronex-api-naxe.onrender.com. То, что видно только на живом HTTPS-адресе, проверено на проде 2026-12-16 (#122,
результаты по пунктам — [handover M3b](../handover/m3b.md), раздел 5).

Пути ниже даны от корня репозитория. Тесты: pytest лежат в `backend/tests/`, e2e в `tests/e2e/`, unit в `tests/unit/`.

## 1. Активы

| Актив | Где | Чем ценен |
|---|---|---|
| Аккаунты: e-mail, имя, хеш пароля | `users` (`backend/app/models.py`) | Вход от чужого имени, перечень зарегистрированных адресов |
| Сессии | cookie `dronex_session` (HttpOnly), в БД только sha256 токена (`auth_sessions`) | Кража даёт полный доступ к аккаунту на 30 дней |
| Ссылки сброса пароля | письмо, в БД только sha256 (`password_resets`) | Захват аккаунта в течение 30 минут |
| Данные карт | `cards`: только brand, last4, exp, holder. Номера и CVV API не принимает | Немного: этих полей не хватает для платежа |
| Заказы и адреса доставки | `orders`, история, уведомления | Персональные данные: где человек живёт и что заказывает |
| Ключи | Локально: `DATABASE_URL` и SMTP в `backend/.env`, публичный токен Mapbox в `.env.local`. На проде: переменные Render и Vercel, в том числе `PROXY_SECRET` | См. раздел 5 |
| Демо-аккаунты «Try demo» | `users.is_demo`, `demo-<uuid>@demo.dronex.invalid` с копией демо-данных; живут сутки | Чужие демо-данные (IDOR между посетителями) и место в бесплатной базе Neon |
| Таблица попыток | `attempts`: `sha256(kind\|ключ)` вместо IP и e-mail | Восстановимые IP и e-mail, см. остаточные риски |

## 2. Участники

- **Аноним.** Видит страницы входа, регистрации и сброса, может вызывать любой `/api/*`, в том числе curl-ом без браузера.
- **Пользователь.** Действует со своей сессией в своём аккаунте.
- **Чужой пользователь.** Тоже вошёл, но пытается прочитать или изменить чужие заказы и карты (IDOR) или заблокировать
  жертве вход.
- **Чужой сайт в браузере жертвы.** Пробует CSRF, встраивание во фрейм, кражу через Referer.
- **Владелец хостинга и журналов.** Видит адреса запросов и журналы Next и API, а также переменные окружения на хостинге
  (Vercel, Render, Neon, Resend).
- **Посетитель демо.** Аноним, нажавший «Try demo»: получает свой аккаунт и пытается увидеть чужие демо-данные, наплодить
  аккаунты или исчерпать общий потолок демо.
- **Соседи по сети (локально).** Порты compose опубликованы на всех интерфейсах, см. остаточные риски.

## 3. Точки входа

| Вход | Где | Защита на входе |
|---|---|---|
| Страницы Next | `src/app/**/page.tsx`, через `src/proxy.ts` | CSP с nonce и заголовки страниц |
| `/api/*` через прокси Next | `src/proxy.ts` (`toApi`: rewrite на `API_URL`, читается во время работы) → FastAPI | Прокси ставит `X-Client-IP` и `X-Proxy-Secret`, одноимённые заголовки браузера перезаписывает или удаляет. В API — middleware `_Boundaries` в `backend/app/errors.py`, сессия, лимиты попыток |
| `/api/*` напрямую (Render; локально :8000) | `backend/start-prod.sh`, `docker-compose.yml` (порт 8000) | При заданном `PROXY_SECRET` без верного секрета — `403 Forbidden`, кроме `GET /api/health`. Без `PROXY_SECRET` (локально) — то же, что через Next: проверки живут в API |
| `GET /api/health` | `backend/app/main.py` | Без БД и без секрета, отвечает `{"ok": true}`: его вызывает проверка работоспособности Render |
| «Try demo» `POST /api/auth/demo` | `backend/app/routers/auth.py` (`demo`), `backend/app/demo.py` | Лимиты 5/ч на IP и 300/сутки на сервис, своя копия данных на посетителя |
| Письма | `backend/app/mail.py` (на проде — HTTP API Resend), ссылка сброса `/restore/new#token=…` | Токен во фрагменте, одноразовый, действует 30 минут |
| Старт API | `backend/app/main.py` (`lifespan`) | Чистка старых записей, `cleanup.run_safely` |

## 4. Угрозы (STRIDE) и меры

Каждая мера указана со ссылкой на код и тест. В e2e проверки выполняются в обеих темах.

### S: подмена (Spoofing)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Перебор пароля на входе | Неудачные попытки: e-mail+IP 5/15 мин, IP 30/15 мин, e-mail 30/час; при превышении `429` и `Retry-After` | `backend/app/routers/auth.py` (`LOGIN_*`), `backend/app/limits.py` (`hit`, `forgive`) | `test_limits.py::test_login_limit_per_email_and_ip`, `test_login_limit_per_email_across_ips`, `test_window_slides`, `test_success_does_not_count`; e2e `auth.spec.ts` («Too many attempts…») |
| Обход лимита параллельными запросами | Проверка и запись в одной транзакции под `pg_advisory_xact_lock`. Попытка записывается до проверки пароля и удаляется при успехе | `limits.py::hit` | `test_limits.py::test_parallel_wrong_logins` (20 одновременных, до Argon2 доходят ровно 5) |
| Подделка IP через `X-Forwarded-For` | uvicorn работает с `--no-proxy-headers` (и на проде), `X-Forwarded-For` нигде не читается | `limits.py::client_ip`, `docker-compose.yml`, `backend/Dockerfile`, `backend/start-prod.sh`, `playwright.config.ts` | `test_limits.py::test_forged_forwarded_for_ignored` |
| Запросы в API в обход сайта | Общий секрет прокси: при заданном `PROXY_SECRET` запрос без верного `X-Proxy-Secret` получает `403 Forbidden` до всех остальных проверок (сравнение `hmac.compare_digest`); исключение — только `GET /api/health`. Секрет ставит прокси Next из переменной сервера (не `NEXT_PUBLIC_*`), заголовок браузера с тем же именем перезаписывается или удаляется | `backend/app/errors.py` (`_Boundaries`), `settings.py` (`proxy_secret`), `src/proxy.ts` (`toApi`) | `test_proxy_secret.py::test_missing_secret_403`, `test_wrong_secret_403`, `test_health_open`, `test_403_has_api_headers`; e2e `api-boundaries.spec.ts` («the API itself refuses a request without the proxy secret»); на проде (2026-12-16) Render напрямую без секрета и с поддельным `X-Proxy-Secret` → `403`, через сайт поддельный секрет перезаписывается |
| Вход `/ws` в обход прокси (WebSocket, M4) | `/ws` — единственный путь API без `X-Proxy-Secret` (прокси Vercel не проводит WebSocket). До `accept` проверяются путь (другие WebSocket-пути закрываются) и `Origin` (из `ALLOWED_ORIGINS`/`APP_URL`, без `Origin` — отказ), затем одноразовый пропуск: `token_urlsafe(32)`, в БД sha256, 30 с, привязан к пользователю и сессии, гасится одним `UPDATE … WHERE used_at IS NULL AND expires_at > now RETURNING`. Не больше 5 соединений на пользователя и 20 на IP (`CF-Connecting-IP` → `X-Forwarded-For` → сокет, доверяются только здесь и только для этого лимита). Сессия пропуска удалена (выход, смена e-mail, сброс пароля, удаление пользователя) → соединение закрывается (1008) на ближайшем тике. Рассылка — только по заказам владельца соединения. Пропуск в журнале uvicorn маскируется | `errors.py::_Boundaries`, `realtime.py` (`ws_ip`, `redeem`, `add`, `tick`), `routers/realtime.py`, `main.py::HideTicket` | `test_realtime.py::test_foreign_origin_rejected`, `test_ticket_once_and_expires`, `test_ws_needs_no_proxy_secret_but_api_does`, `test_connection_cap`, `test_ip_cap_uses_cloudflare_header_on_ws`, `test_subscribe_only_own_orders`, `test_logout_closes_connection`, `test_password_reset_closes_connection`, `test_deleted_user_closes_connection`, `test_ticket_hidden_in_uvicorn_log` |
| Подделка IP посетителя | IP берётся из `X-Client-IP` только у запроса с верным секретом, иначе — адрес соединения. Прокси пишет в `X-Client-IP` заголовок `x-real-ip` только на Vercel (`process.env.VERCEL`; Vercel ставит его сам и перезаписывает клиентский), вне Vercel — `127.0.0.1`. Без `PROXY_SECRET` `X-Client-IP` не читается (поведение M3) | `limits.py::client_ip`, `errors.py::_Boundaries` (`via_proxy`), `src/proxy.ts` | `test_proxy_secret.py::test_client_ip_from_proxy`, `test_no_secret_configured_keeps_m3`; e2e `api-boundaries.spec.ts` («X-Client-IP and X-Proxy-Secret from the browser never reach the API»). На проде (2026-12-16): 6 неверных входов через сайт с разными поддельными `X-Client-IP`/`X-Forwarded-For`/`X-Real-IP` → `401×5, 429`, то есть подделка заголовков IP не действует. Проверка со второго IP (2026-12-16): после 6 неверных входов координатора на один e-mail (`401×5, 429`) владелец с телефона через мобильную сеть ввёл тот же e-mail с неверным паролем → `401`, не `429`: `X-Client-IP` доходит, посетители различаются по IP |
| Обход лимитов по IP сменой адреса IPv6 | Для всех правил с IP в ключе IPv6 считается по сети `/64`; IPv4, записанный как IPv6 (`::ffff:a.b.c.d`), — как свой IPv4 | `limits.py::ip_key`, `client_ip` | `test_proxy_secret.py::test_ipv6_grouped_by_64`, `test_ipv6_email_ip_key_grouped_by_64`, `test_ip_key` |
| Попытки, записанные на чужой IP (поле «e-mail» равно IP) | У каждого правила свой `kind`, ключ e-mail+IP — однозначный `json.dumps([email, ip])` | `routers/auth.py`, `limits.py` | `test_limits.py::test_login_email_cannot_charge_an_ip` |
| Перебор текущего пароля при смене e-mail | 5 неудачных за 15 минут на пользователя | `backend/app/routers/me.py` (`CURRENT_PASSWORD`) | `test_limits.py::test_current_password_limit`; `test_me.py::test_email_change_needs_current_password` |
| Перебор токена сброса | 20 неудачных подтверждений за 15 минут с IP; токен `token_urlsafe(32)`; действует только самая новая ссылка, 30 минут, один раз | `backend/app/routers/password_reset.py` | `test_limits.py::test_reset_confirm_limit`; `test_password_reset.py::test_token_works_once`, `test_only_newest_token_works`, `test_token_expires_after_30_minutes` |
| Кража или подделка сессии | Токен случайный, в БД только sha256, cookie HttpOnly и `SameSite=Lax`, срок 30 дней | `backend/app/auth.py` (`start_session`, `current_user`) | `test_auth.py::test_cookie_flags_and_token_stored_hashed`, `test_forged_cookie_is_401`, `test_expired_session_is_401_and_deleted` |
| Хранение паролей | Argon2id; для неизвестного e-mail проверяется фиктивный хеш | `auth.py` (`hasher`, `_DUMMY_HASH`) | `test_auth.py::test_password_never_stored_plain`, `test_wrong_password_and_unknown_email_look_the_same` |
| Массовая регистрация | 10 в час с IP | `routers/auth.py` (`REGISTER`) | `test_limits.py::test_register_limit_per_ip` |
| Вход в демо-аккаунт посторонним | Пароль демо-аккаунта случайный (`token_urlsafe(32)`), хранится только хеш Argon2 и нигде не показывается; адрес на `.invalid`, письма сброса никуда не уходят. Сменить e-mail без пароля нельзя | `backend/app/demo.py` (`create`) | `test_demo.py::test_demo_creates_and_signs_in`, `test_demo_cannot_change_email` |

### T: изменение данных (Tampering)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| CSRF: изменяющий запрос с чужого сайта | Cookie `SameSite=Lax`; `POST/PATCH/PUT/DELETE` с `Origin` не из `ALLOWED_ORIGINS` (по умолчанию origin `APP_URL`) получает `403 Forbidden origin`; тело только `application/json` (`415`) | `backend/app/errors.py` (`_Boundaries`, `_allowed_origins`), `settings.py` (`allowed_origins`) | `test_boundaries.py::test_foreign_origin_rejected`, `test_allowed_origins_list`, `test_origins_case_insensitive`; `test_auth.py::test_mutation_requires_json`; e2e `api-boundaries.spec.ts` (через прокси Next); на проде (2026-12-16) чужой `Origin` на `POST /api/auth/demo` → `403` |
| Подмена цены, статуса или суммы заказа клиентом | Сервер сам считает цену и сумму к оплате, поля клиента игнорируются | `backend/app/routers/orders.py` | `test_orders.py::test_quote_equals_create_and_ignores_client_price`; `test_pay.py::test_pay_starts_flight_and_ignores_client_fields` |
| Двойная оплата и повтор промокода в гонке | Заказ блокируется на время оплаты (`FOR UPDATE`), повтор — `409` | `backend/app/routers/orders.py` (`/pay`) | `test_pay.py::test_two_concurrent_payments_one_wins`, `test_one_promo_on_two_orders_concurrently` |
| Поддельный вебхук mono: «оплачено» без оплаты | `POST /api/payments/mono/webhook` идёт без сессии и `Origin`, поэтому доверие — только подпись: ECDSA (`X-Sign`) по сырым байтам тела, публичный ключ mono берётся у mono. Подпись не сошлась → `400`, ничего не меняется. Ключ перезапрашивается при неверной подписи не чаще раза в минуту (`KEY_REFRESH_S`), иначе поддельные вебхуки заливали бы запросами mono. Ключ недоступен → `503`: mono повторит, а сверка `reconcile()` раз в минуту спрашивает статус счетов сама. Тело не логируется | `backend/app/mono.py` (`verify`, `_pubkey`), `routers/payments.py::mono_webhook`, `payments.py` (`reconcile`) | `test_mono.py`, `test_payments.py`; на проде (2026-12-16) вебхук с поддельной подписью через сайт → `400`, настоящий подписанный вебхук через сайт сошёлся (проверил владелец) |
| Деньги: заказ «оплачен» не по данным mono, ошибки округления, повтор и порядок вебхуков | Заказ оплачен только по данным mono: подписанный вебхук или ответ mono о статусе счёта (страница возврата и сверка), всё через одну функцию `apply_mono`; сумма в гривне считается сервером (`Decimal`, копейки, курс `MONO_UAH_PER_USD`), клиент её не присылает. Идемпотентность и порядок: новее `modifiedDate` побеждает, старое отбрасывается; изменения заказа и транзакций — под блокировкой строки заказа. Промокод держится на время оплаты и освобождается при `failure`/`expired`. Возврат — запись `refund` с `extRef`, неудачный возврат виден как «Refund failed» | `backend/app/payments.py` (`total_usd`, `uah_kop`, `apply_mono`), `routers/orders.py` | `test_payments.py`, `test_mono.py`, `test_pay.py::test_one_promo_on_two_orders_concurrently` |
| XSS: внедрённый скрипт | Строгая CSP: `script-src 'self' 'nonce-…' 'strict-dynamic'`, в production без `'unsafe-inline'` и `'unsafe-eval'`; nonce новый на каждый запрос; React экранирует вывод; единственный inline-скрипт (тема) получает nonce | `src/proxy.ts`, `src/lib/csp.ts`, `src/app/layout.tsx` | `tests/unit/csp.spec.ts`; e2e `security-headers.spec.ts` (nonce разный и стоит на скрипте темы); e2e `screens.spec.ts` (в консоли нет нарушений CSP ни на одном экране) |
| Clickjacking | `frame-ancestors 'none'` | `src/lib/csp.ts` | `tests/unit/csp.spec.ts` («mapbox and framing») |
| Подмена `<base>`, отправка форм наружу, плагины | `base-uri 'none'`, `form-action 'self'`, `object-src 'none'` | `src/lib/csp.ts` | `tests/unit/csp.spec.ts` |

### R: отказ от действий (Repudiation)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Нет следа, кто что сделал | Журнал аудита не ведётся. Есть журнал запросов uvicorn и Next, `paid_at` у заказов, уведомления по статусам | — | — |

Это осознанно: оплата — только тестовый режим mono. Журнал аудита платежей не ведётся: след — таблица транзакций (оплата, возврат, статус, время) и журнал запросов Render; полноценный аудит — вне M4, см. раздел 8.

### I: раскрытие информации (Information disclosure)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Перечисление аккаунтов через вход | Одинаковый `401` и одинаковое время (фиктивный хеш). Сверх лимита ответ `429` тоже одинаков, пароль не проверяется | `routers/auth.py`, `limits.py` | `test_auth.py::test_wrong_password_and_unknown_email_look_the_same`; `test_limits.py::test_login_429_same_for_unknown_email` |
| Перечисление через сброс пароля | Всегда `202`, вся работа в фоне; лимит по IP срабатывает молча | `routers/password_reset.py` | `test_password_reset.py::test_unknown_and_known_email_answer_the_same`; `test_limits.py::test_reset_request_limit_is_silent` |
| Токен сброса в журналах и Referer | Ссылка `/restore/new#token=…`: фрагмент не уходит на сервер. Страница сразу убирает токен из адреса (`history.replaceState`), `Referrer-Policy: no-referrer` | `password_reset.py` (`_send_link`), `src/app/restore/new/page.tsx`, `src/proxy.ts` | `test_password_reset.py::test_letter_has_link_and_ttl`; e2e `password-reset.spec.ts` (ни один запрос не несёт токен ни в URL, ни в `Referer`) |
| Чужие заказы и карты (IDOR) | Все выборки идут по `user_id` текущей сессии, на чужое — `404` | `routers/cards.py::_own`, `routers/orders.py` | `test_cards.py::test_foreign_card_is_404`; `test_orders.py::test_foreign_or_missing_order_is_404`; `test_pay.py::test_card_must_be_own` |
| Демо-посетители видят данные друг друга или владельца | У каждого посетителя свой пользователь `is_demo` с собственной копией данных (номера трекинга уникальны); общего демо-аккаунта на проде нет: сид Julia не запускается (`start-prod.sh` — только `seed --catalog`) | `backend/app/demo.py`, `app/seed.py` (`fill_demo`, `seed_catalog`), `backend/start-prod.sh` | `test_demo.py::test_two_demos_are_isolated` (чужой заказ — `404`, заказы Julia не пересекаются), `test_demo_retries_tracking_collision` |
| Номер карты и CVV | API их не принимает, хранятся только brand/last4/exp/holder | `routers/cards.py` (`CardIn`), `routers/orders.py` | `test_cards.py::test_number_and_cvv_never_accepted`; `test_pay.py::test_card_details_are_refused` |
| Кэширование ответов API (в браузере и в кэше Vercel) | На каждом ответе API, включая ошибки и `403` секрета, есть `Cache-Control: no-store` и `X-Content-Type-Options: nosniff`. Кэш Vercel для внешних rewrite следует `Cache-Control` ответа, поэтому `no-store` обязателен | `errors.py::_Boundaries`; для 500 — `errors.py::_crash` | `test_boundaries.py::test_api_headers`, `test_unhandled_error_is_500_json_without_details`; `test_proxy_secret.py::test_403_has_api_headers`; e2e `api-boundaries.spec.ts` (через прокси Next). На Vercel (2026-12-16): `no-store`, `nosniff`, `x-vercel-cache: MISS` |
| Детали ошибок в ответе 500 | `{"message": "Internal server error"}` без текста исключения (traceback уходит только в журнал сервера) | `errors.py::_crash` | `test_boundaries.py::test_unhandled_error_is_500_json_without_details` |
| Пароли и параметры SQL в журналах | Ошибки БД без параметров; неразбираемый `DATABASE_URL` даёт `DATABASE_URL is not a valid database URL` без текста строки и без цепочки исключений (раньше `ValueError` SQLAlchemy цитировал строку с паролем); ошибка настроек (например, нет `DATABASE_URL`) не печатает значения остальных переменных (`hide_input_in_errors`, иначе pydantic выводит `input_value` с `PROXY_SECRET` и `RESEND_API_KEY`); почта пишет в журнал только домен получателя и тип ошибки — и по SMTP, и через HTTP API Resend (ключ и текст письма в журнал не попадают); чистка — только счётчики | `auth.py`, `db.py::parse_db_url` (и для alembic), `settings.py` (`hide_input_in_errors`), `mail.py::send`, `cleanup.py` (в журнал идёт только словарь счётчиков `removed`) | `test_auth.py::test_db_errors_do_not_leak_parameters`; `test_db_url.py::test_bad_url_error_hides_password`, `test_settings_error_hides_other_secrets`; `test_password_reset.py::test_smtp_failure_still_202`; `test_mail.py::test_resend_failure_logs_domain_only` (в журнале нет ключа и текста письма); для чистки отдельного теста нет, мера видна в коде `cleanup.run` |
| Превью-деплои ходят в прод-API и прод-базу с общими переменными | Превью Vercel выключены, собирается только Production из `main` (настройка панели Vercel, не код) | `docs/deploy.md`, раздел 5 | Автотеста нет: настройка хостинга (панель Vercel) |
| Открытые IP и e-mail в таблице попыток | Хранится только `sha256(kind\|ключ)` | `limits.py::hit`, `models.py::Attempt` | `test_limits.py::test_keys_are_hashed` |
| MIME-sniffing, лишние API браузера | Для страниц `nosniff` и `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()` | `src/proxy.ts` | e2e `security-headers.spec.ts` |
| Перехват по http | `Strict-Transport-Security: max-age=63072000; includeSubDomains` в production (без `preload`: `*.vercel.app` — не наш домен); флаг `Secure` у cookie задаётся настройкой `SESSION_COOKIE_SECURE` (на Render — `true`, `docs/deploy.md`) | `src/proxy.ts`, `backend/app/settings.py` | Автотеста нет (e2e идут на `next dev`, где HSTS выключен); в production-сборке проверял вручную QA PR #105. На проде (2026-12-16): `http://` → `308` на `https://`, HSTS `max-age=63072000; includeSubDomains`, cookie `dronex_session` с `HttpOnly; Secure; SameSite=lax` |

### D: отказ в обслуживании (Denial of service)

| Угроза | Мера | Код | Тест |
|---|---|---|---|
| Большое тело запроса | Больше 16 КБ — `413`: по `Content-Length` сразу, при потоковой передаче поток обрывается на 16 КБ + 1 чанк, в память целиком не читается. Неверный `Content-Length` — `400` | `errors.py::_Boundaries` (`MAX_BODY`, `capped_receive`) | `test_boundaries.py::test_body_over_16kb_with_length`, `test_body_over_16kb_streamed`, `test_body_at_limit_passes`, `test_bad_content_length` |
| Нагрузка Argon2 перебором | Лимит проверяется до поиска пользователя и до Argon2 | `routers/auth.py`, `limits.py` | `test_limits.py::test_login_429_same_for_unknown_email` (сверх лимита Argon2 не вызывается) |
| Спам письмами сброса | Не больше 1 письма в 60 с и 5 в час на пользователя, плюс 10 запросов в час с IP | `routers/password_reset.py` | `test_password_reset.py::test_rate_limit`, `test_concurrent_requests_send_one_letter`; `test_limits.py::test_reset_request_limit_is_silent` |
| Рост таблиц | При старте API удаляются истёкшие сессии, ссылки сброса, попытки и демо-пользователи старше суток (их заказы, карты и сессии — каскадом). Render Free засыпает, поэтому API стартует заново после каждого сна | `backend/app/cleanup.py`, `main.py::lifespan` | `test_cleanup.py::test_cleanup_removes_only_old`, `test_cleanup_removes_old_demo_users`, `test_cleanup_runs_on_startup` |
| Заполнение базы демо-аккаунтами | «Try demo»: 5 в час на IP (`/64` для IPv6, правило по IP) и 300 в сутки на весь сервис; проверка и запись под блокировкой, параллельные запросы не проходят сверх лимита. Перед созданием удаляются демо старше суток. Каталог проверяется до лимитов: без него `503`, попытка не расходуется | `routers/auth.py` (`DEMO`, `DEMO_ALL`, `demo`), `backend/app/demo.py` (`catalog`, `purge_old`) | `test_demo.py::test_demo_limit_per_ip`, `test_demo_parallel_does_not_exceed`, `test_demo_global_cap`, `test_purge_old_demos`, `test_demo_without_catalog_is_503_and_free`. e2e `demo.spec.ts` («Try demo limit shows the error») проверяет только показ ошибки `429` на экране (ответ подменён), не сам лимит |
| Повтор изменяющего запроса во время сна API | Изменяющие запросы (`POST`, в том числе «Try demo») не обрываются и не повторяются. `GET` повторяется только при `502/503/504` и обрывается через 90 с (`abortTimer`) с ошибкой экрана | `src/api/http.ts` (`api`, `GIVE_UP`, `abortTimer`) | e2e `waking.spec.ts` («slow API shows the waking screen once, the demo request is sent once», «GET 503 is retried, POST is not», «a request hanging for 90 s ends in "Try again"…») |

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
| Строка базы на проде (`DATABASE_URL`, Neon) | Переменная Render | Владелец, Render, Neon | Сменить пароль роли в Neon (Roles → Reset password), обновить переменную в Render (передеплой) — `docs/deploy.md`, «Откат» |
| Секрет прокси (`PROXY_SECRET`) | Переменные Render **и** Vercel (одно значение, `openssl rand -hex 32`) | Владелец, Render, Vercel. В клиентский JS не попадает: переменная сервера, не `NEXT_PUBLIC_*` | Новое значение в обеих панелях, затем Redeploy в Vercel. Пока значения расходятся, API отвечает `403` на всё, кроме `GET /api/health` |
| Пароль демо-пользователя (`DEMO_PASSWORD`) | `backend/.env` (локально). На проде **не задаётся**: Julia там не создаётся | Владелец и все, кому он его дал (это демо-вход) | Поменять в `backend/.env` и перезапустить API: сид пересоздаёт Julia |
| Ключ API Resend (`RESEND_API_KEY` на проде; локально по SMTP — `SMTP_PASSWORD`) | `RESEND_API_KEY` — только переменная Render (в `backend/.env` не задаётся, иначе e2e уйдут мимо Mailpit) | Владелец, Render | Выпустить новый ключ в Resend, удалить старый, обновить переменную в Render |
| Токен Mapbox (`NEXT_PUBLIC_MAPBOX_TOKEN`) | `.env.local`; на проде — отдельный токен в переменных Vercel, встраивается при сборке | **Все**: переменная `NEXT_PUBLIC_*` встраивается в клиентский JS и видна в браузере | Новый токен в кабинете Mapbox, старый удалить, Redeploy. Прод-токен ограничен URL сайта (`docs/deploy.md`, раздел 6), карта на проде с ним работает (2026-12-16) |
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
| Локально все браузеры за Next — один IP | Вне Vercel прокси пишет `X-Client-IP: 127.0.0.1` (клиент мог бы подделать `x-real-ip`), поэтому лимиты по IP общие для всех локальных пользователей (e2e поднимает их через `RATE_LIMIT_IP_FACTOR=1000`) | Только локальная разработка. На Vercel IP — из `x-real-ip` (M3b, см. ниже) |
| Общий `PROXY_SECRET` в двух панелях | Секрет лежит и в Render, и в Vercel. Утечка из любой панели позволяет ходить в API напрямую с любым `X-Client-IP`, то есть обходить все лимиты по IP (лимиты по e-mail и общий потолок демо остаются). Ротация — только в обеих панелях сразу, иначе сайт получает `403` | Ротация по разделу 5. Подпись запросов вместо статического секрета — если появится повод |
| Доверие к `x-real-ip` Vercel | IP посетителя на проде — то, что Vercel пишет в `x-real-ip`. Что Vercel перезаписывает клиентский заголовок, взято из документации, автотестом не проверяется | На проде 2026-12-16: поддельные `X-Client-IP`/`X-Forwarded-For`/`X-Real-IP` через сайт не действуют (лимит входа сработал на 6-й попытке). API получает IP посетителя: лимит входа не задевает другой IP (проверка со второго IP, 2026-12-16). Запасной путь из спецификации не понадобился |
| Сон Render Free | API засыпает через 15 минут без запросов, первый запрос после сна — около минуты (экран пробуждения). Доступность, не конфиденциальность | Принято владельцем (бесплатный хостинг). Платный тариф — вне M3b |
| Письма только владельцу | Resend без своего домена (`onboarding@resend.dev`) доставляет только на адрес владельца аккаунта Resend: посетители писем сброса не получат | Принято владельцем. Свой домен — вне M3b |
| «Try again» после 90 с может создать второй демо-аккаунт | Через 90 с экран пробуждения скрывается и появляется «Try again», но первый `POST /api/auth/demo` не обрывается и может завершиться на сервере. Повтор создаёт ещё один аккаунт; оба тратят лимит 5/ч и живут сутки | Принято: лишний аккаунт ограничен лимитом и чисткой |
| Общий потолок демо исчерпывается одним атакующим | 300 демо в сутки на весь сервис: с множества IP (или `/64`) любой может выбрать потолок, и до конца окна «Try demo» отвечает `429` всем (DoS демо). Вход и регистрация при этом работают | Принято спецификацией (потолок защищает 1 ГБ Neon). CAPTCHA — если это случится |
| `HEAD /api/health` → `403` | Без секрета открыт только `GET /api/health`. Мониторинг, который ходит методом `HEAD`, увидит `403` | Render проверяет методом `GET`. Внешний мониторинг (M7) — настраивать на `GET` |
| Пароль Neon в логе Render | 2026-12-16 строка `DATABASE_URL` с ошибкой уронила старт, и текст ошибки с паролем попал в лог Render. Код исправлен (`parse_db_url`), но лог хранит старую запись | После инцидента 2026-12-16 пароль следует сменить (`docs/deploy.md`, «Откат») |
| Запросы без `Origin` проходят | curl и pytest его не шлют. Браузеры шлют `Origin` на любой `POST/PATCH/PUT/DELETE`, поэтому CSRF это не открывает | Нет |
| HSTS отдаётся и по http (`next start` локально) | По http браузеры этот заголовок игнорируют, так что вреда нет. Он заработает только на HTTPS. `preload` не добавляем: `*.vercel.app` не наш домен | На проде (HTTPS) заголовок отдаётся и действует, проверено 2026-12-16 |
| Cookie без `Secure` локально | `SESSION_COOKIE_SECURE=false` нужен для http://localhost; на Render задаётся `true` (`docs/deploy.md`) | На проде cookie с `Secure`, проверено 2026-12-16 |
| `style-src 'unsafe-inline'` | Inline-стили ставят React и Mapbox. Скрипты при этом строгие | Принято спецификацией |
| Публичный токен Mapbox | `NEXT_PUBLIC_MAPBOX_TOKEN` виден любому в браузере; без ограничения по URL его можно использовать на чужом сайте за счёт владельца | На проде отдельный токен с URL restrictions (`docs/deploy.md`, раздел 6), подтверждено 2026-12-16. Локальный токен не ограничен |
| CSP с настоящей картой Mapbox не в автотестах | В e2e токена нет. Разрешения для Mapbox проверены unit-тестом `buildCsp` | Проверено на проде 2026-12-16: «Try demo», трекинг с картой в обеих темах, консоль без нарушений CSP. При изменении CSP — повторить вручную |
| Чистка только при старте API | Cron на Render Free нет. Если API долго не засыпает, истёкшие сессии, ссылки сброса и попытки копятся (медленно). Демо старше суток удаляются ещё и перед каждым новым демо | Расписание — когда появится хостинг с cron (M7) |
| Порты compose открыты на всех интерфейсах | `5432`, `8000`, `1025`, `8025` доступны из локальной сети. Mailpit (`8025`) показывает письма сброса всем в сети | Локальная разработка. При необходимости привязать к `127.0.0.1:` в `docker-compose.yml` |
| Origin из `ALLOWED_ORIGINS` и `APP_URL` сравнивается строго по схеме, хосту и порту | Регистр не важен (`_allowed_origins()` приводит к нижнему, `test_boundaries.py::test_origins_case_insensitive`), а явный порт по умолчанию (`https://x:443`) или не та схема (`http` вместо `https`) не совпадут с `Origin` браузера: будет 403, утечки нет | `docs/deploy.md`: точный адрес из Vercel → Domains, без `/` и порта |
| Лимит 20 соединений `/ws` на IP и `X-Forwarded-For` | `realtime.ws_ip` берёт `CF-Connecting-IP` первым. Cloudflare перед Render сам ставит этот заголовок, клиентский отклоняет (`403`), поэтому подделанный `X-Forwarded-For` не используется. **Проверено на проде (2026-12-16):** 5 демо-пользователей × 5 соединений с одного IP, у каждого соединения свой поддельный `X-Forwarded-For` → открылось 20 из 25, остальные `403`. Защита зависит от Cloudflare перед Render: клиентский `X-Forwarded-For` до API доходит, и код берёт его первым (левым) адресом, если `CF-Connecting-IP` нет | При смене хостинга снова проверить `X-Forwarded-For` (тот же опыт: 25 соединений, ожидается 20 открытых); пропуск одноразовый, лимит 5 соединений на пользователя остаётся в любом случае |
| Нет журнала аудита | См. «R» | Вне M4 (есть таблица транзакций) |
| Dev-зависимости с уязвимостями | См. раздел 6 | Обновить с согласия владельца |

### Закрыто в M3b

| Было в M3 | Чем закрыто |
|---|---|
| `client_ip` за прокси хостинга, «X-Forwarded-For за прокси» | `X-Forwarded-For` по-прежнему не читается (`--no-proxy-headers` и в `start-prod.sh`); IP посетителя приходит в `X-Client-IP` только вместе с верным секретом прокси (раздел 4, S). На проде (#122): секрет доходит, поддельные заголовки IP не действуют; посетители различаются по IP (проверка со второго IP, 2026-12-16) |
| Старая форма ссылки `?token=` ещё принимается | `/restore/new` читает только `#token=` (PR #127); e2e `password-reset.spec.ts` («old ?token= link no longer works») |
| Origin сайта на хостинге | Как задать `APP_URL` и `ALLOWED_ORIGINS` точно — `docs/deploy.md`, «Порядок шагов» (п. 3 и 6) и раздел 4 «Render (API)» |
| `API_URL` фиксируется при `next build` | Rewrite из `next.config.js` убран, `src/proxy.ts` читает `API_URL` во время работы |

## 8. Будущие поверхности

- **M4, оплата и вебхуки: сделано** (plata by mono вместо Stripe; строки «Поддельный вебхук mono» и «Деньги» в разделе T).
  Остаётся: журнал аудита платежей; боевой режим mono — только по решению владельца и с повторной проверкой этого раздела.
- **M4, WebSocket (живая карта): сделано.** Вход `/ws` — строка «Вход `/ws` в обход прокси» в разделе S; CSP `connect-src`
  включает `wss:` адреса API (хост — из `API_URL`, `PUBLIC_WS_URL` должен совпадать). На проде (2026-12-16): `/ws` без пропуска,
  с чужого `Origin` и с повторным пропуском → `403`; с пропуском — 7 `tick` за 6 с. Лимит 20 соединений на IP держит при поддельном `X-Forwarded-For` (25 соединений → 20 открыто; зависит от Cloudflare перед Render, раздел 7).
- **M5–M6, LLM и инструменты агента.** Prompt injection через данные пользователя (адреса, имена, заметки) и через
  результаты инструментов. Инструменты агента — только от имени текущего пользователя и с той же проверкой `user_id`,
  что в API (нет IDOR через агента). Изменяющие действия (оплата, отмена) — только с подтверждением пользователя.
  Лимиты на запросы к LLM (стоимость — тоже DoS). В журналах и промптах ни ключей, ни данных карт. Ключ провайдера
  LLM — секрет сервера, добавить его в раздел 5.
