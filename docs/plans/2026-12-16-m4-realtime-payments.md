# M4: Real-time и платежи

> **Для агентов:** задачи режет `task-planner` в GitHub issues; каждую `### Task` делает `dev-agent` в своём worktree,
> затем `review-agent` и `qa-agent` — см. `docs/process/task-workflow.md`. Шаги — чек-листы `- [ ]`.
> Перед кодом — скилл `ponytail`. Строки `Blocked by` и `Метки` у задачи переносятся в issue как есть.
> Задачи с 🔒 в заголовке координатор запускает на Opus.

**Goal:** полёт дрона ведёт сервер (план с ветром и задержками, ETA меняется, обновления по WebSocket), оплата — через
plata by mono в тестовом режиме (страница mono, подписанные вебхуки, отмена с возвратом до вылета) или имитацией
сохранённой картой, с историей транзакций.

**Architecture:** при подтверждении оплаты в заказ записывается план полёта (`departs_at` = оплата + 30 с, базовая
длительность, заранее разыгранные события); положение, этап и ETA — чистая функция плана и времени (`app/flight.py`),
общая для REST, WebSocket и SQL-статусов. Платежи — таблица `payments` и одна идемпотентная функция обновления по данным
mono (вебхук, сверка, проверка после возврата). WebSocket — прямой вход в Render по одноразовому пропуску; фоновая задача
в API рассылает тики, события и доставку; сверка с mono — та же задача раз в минуту.

**Tech Stack:** FastAPI, SQLAlchemy async, PostgreSQL, Next 16; новые пакеты (разрешены владельцем 2026-12-16) —
`websockets`, `cryptography`; провайдер — plata by mono (эквайринг monobank), тестовый токен.

**Spec:** `docs/spec/2026-12-16-m4-realtime-payments-design.md` (читать вместе с планом).

## Global Constraints

- Новые пакеты — только `websockets` и `cryptography` (Python, через `uv add`). Других npm/Python пакетов нет.
- Деньги: цены в приложении в `$` (`Numeric(10,2)`); в mono — гривна, `ccy=980`, сумма в копейках
  `round(total_usd * MONO_UAH_PER_USD * 100)`; курс — настройка `mono_uah_per_usd`.
- Заказ оплачен **только** по данным mono (вебхук с верной подписью или ответ «статус счёта»), никогда по слову браузера.
- Вылет — через **30 с** после подтверждения оплаты (`HOLD_S = 30`); отмена разрешена, пока `now < departs_at`, иначе
  `409 "The drone has already left"`.
- События полёта: 0–2 на полёт, в среднем ~1, тип `wind` или `hold`, задержка 30–120 с каждое, сумма ≤ 50% базовой
  длительности; генератор `random.Random(order.id.int)`. ETA для клиента никогда не уменьшается.
- Пропуск WebSocket: `secrets.token_urlsafe(32)`, в базе sha256, срок 30 с, одноразовый, привязан к пользователю.
  `/ws` — единственный путь API без `X-Proxy-Secret`; `Origin` — из `ALLOWED_ORIGINS`; не больше 5 соединений на
  пользователя.
- Секреты (`MONO_TOKEN`, `PROXY_SECRET`) — только `backend/.env` владельца и панель Render; агенты их не видят. Номер
  карты и CVV не проходят через наш код (только страница mono; имитация — как в M2: только `card_id`).
- Имитация сохранённой картой подписана в интерфейсе как демо; провайдер в `payments` — `demo_card`; демо-данные сида —
  `demo_seed`.
- Агентам: контейнеры `dronex-*`, `docker compose` (даже `ps`), порты 3000/8000, база `dronex` — не трогать; живой API —
  только через `tests/e2e/e2e_db.py setup|url|drop`. Не ходить в api.monobank.ua с токеном владельца (его у агентов нет):
  в тестах — заменитель mono.
- Проверки перед PR: `cd backend && ~/.local/bin/uv run pytest`, `npm run lint`, `npm run build`, `npm run test:e2e` —
  зелёные, вывод — в PR. Задачи, меняющие бэкенд, — QA собирает Docker-образ и стартует `./start-prod.sh` на чистой базе.

## Review Focus

1. Вебхук `success` пришёл дважды и вперемешку со старым `processing` — заказ оплачен один раз, план полёта не
   перезаписан, статус не откатился → тест в Task 3.
2. Пользователь жмёт «Cancel» в последнюю секунду до вылета, а тик симулятора уже на вылете — либо отмена (и полёта нет),
   либо `409` (и полёт идёт); не оба → тест в Task 2 (граница `departs_at` по `clock`).
3. Перезапуск API посреди полёта с наступившим ветром — после старта ETA и точка те же, что до перезапуска → тест в Task 1.
4. Вкладка открыта с пропуском, который уже использован другой вкладкой, или чужим `Origin` — соединение закрыто до
   `accept`, никаких данных → тест в Task 4.
5. Повторный «Pay» по заказу с действующим счётом mono — тот же `pageUrl`, второй счёт не создаётся, промо не списано
   дважды → тест в Task 3.

---

### Task 1: 🔒 План полёта с событиями

**Blocked by:** —
**Метки:** type:feature

**Files:**
- Create: `backend/app/flight.py`, `backend/migrations/versions/0005_flight_plan.py`, `backend/tests/test_flight.py`
- Modify: `backend/app/models.py` (`Order`), `backend/app/orders.py`, `backend/app/routers/orders.py` (`tracking`, `out`,
  `pay` — только запись плана), `backend/app/routers/notices.py`, `backend/app/routers/history.py`, `backend/app/seed.py`,
  `src/api/tracking.ts` (новые поля ответа), `src/api/schema.d.ts` (`npm run gen:api`)

**Interfaces:**
- Produces: `Order.payment_status: str` — `unpaid | pending | paid | cancelling | cancelled` (server_default `unpaid`;
  миграция: `paid`, если `paid_at` есть); `Order.departs_at: datetime | None`; `Order.delay_s: int` (сумма задержек
  плана, default 0); `Order.events: list[dict]` (JSONB, `[{"at": float 0..1, "kind": "wind"|"hold", "delayS": int}]`).
  Миграция для старых оплаченных: `departs_at = paid_at`, `delay_s = 0`, `events = []`.
- Produces: `flight.HOLD_S = 30`; `flight.plan(order_id: uuid.UUID, duration_s: int) -> tuple[int, list[dict]]`
  (`delay_s`, события); `flight.start(order: Order, now: datetime) -> None` — ставит `paid_at=now`,
  `departs_at=now+HOLD_S`, `delay_s`/`events` из `plan`, `payment_status="paid"`.
- Produces: `flight.state(order: Order, now: datetime) -> FlightState` (dataclass): `progress: float`,
  `position: tuple[float, float]`, `stage: Literal["accepted","sent","arriving","delivered"]`, `eta: datetime`,
  `events: list[{"at": datetime, "kind", "delayS"}]` (только наступившие), `stages: list[{"stage", "at": datetime}]`.
  `arriving` — с 70% пути. `hold` — точка стоит `delayS` секунд; `wind` — следующий участок (5% пути) идёт на `delayS`
  дольше. Конец полёта = `departs_at + duration_s + delay_s`.
- Produces: `orders.Status` += `payment_pending`, `cancelling`, `cancelled`; `orders.status(order, now)` через
  `payment_status` и `flight.state`; SQL `orders.delivered_at` = `departs_at + (duration_s + delay_s) секунд` только при
  `payment_status = 'paid'` (иначе NULL).
- Produces: `GET /api/orders/{id}/tracking` → `{orderId, route, position, progress, stage, stages, events, eta,
  departsAt, status}`; `409`, если заказ не оплачен.

- [ ] **Step 1: Падающие тесты** `test_flight.py` (время — фикстура `clock`):

```python
def test_plan_is_deterministic_and_bounded():   # plan(id, 600) дважды → равны; по 1000 id: 0..2 события, delay 30..120, сумма ≤ 300, среднее число событий 0.7..1.3
def test_accepted_until_departure():             # start(now); state(now+29s).stage == "accepted", position == route[0]; state(now+31s).stage == "sent"
def test_eta_grows_only_when_event_happens():    # события в плане; eta до события == departs+duration; после — +delayS; по шагам 1 с eta не убывает
def test_hold_stops_and_wind_slows():            # на hold позиция не меняется delayS секунд; на wind участок длиннее на delayS
def test_delivered_at_end_including_delays():    # state(departs+duration+delay_s).stage == "delivered"; на секунду раньше — нет
def test_state_survives_reload(db):              # заказ из базы после commit и новой сессии → тот же state, что до (Review Focus 3)
async def test_delivered_at_sql_matches_python(db, clock): # notices/history видят доставку ровно когда state().stage == "delivered"; unpaid/cancelled — никогда
async def test_tracking_endpoint_shape(client):  # оплаченный заказ → поля ответа выше; неоплаченный → 409
```

- [ ] **Step 2:** `~/.local/bin/uv run pytest tests/test_flight.py` → FAIL.
- [ ] **Step 3: Реализовать.** Существующий `pay` (имитация, M2) вызывает `flight.start`. Сид/«Try demo»: оплаченные
  заказы — через `flight.start` с прошлым `now` (так в демо сразу 2 в полёте, 3 доставлены, как сейчас). Старый
  `orders.STAGES`/`stages()` заменить на `flight`. Фронтенд `tracking.ts`: брать `position`/`stage`/`eta` из ответа
  (интерполяция между ответами — по желанию исполнителя), опрос раз в 2 с — это и будет запасной путь Task 7.
- [ ] **Step 4:** весь pytest, lint, build, e2e → PASS (сценарии трекинга M1–M3b не изменились, кроме 30 с «Accepted»).
- [ ] **Step 5: Commit** `feat(backend): server flight plan with wind and delays`.

---

### Task 2: 🔒 Транзакции, имитация картой и отмена до вылета

**Blocked by:** Task 1
**Метки:** type:feature

**Files:**
- Create: `backend/app/payments.py`, `backend/app/routers/payments.py`, `backend/migrations/versions/0006_payments.py`,
  `backend/tests/test_payments.py`
- Modify: `backend/app/models.py`, `backend/app/routers/orders.py` (`pay`, новый `cancel`), `backend/app/seed.py`,
  `backend/app/main.py`

**Interfaces:**
- Consumes: `flight.start`, `Order.payment_status`, `Order.departs_at` (Task 1).
- Produces: модель `Payment`: `id`, `order_id`, `user_id` (каскад), `provider` (`mono|demo_card|demo_seed`), `kind`
  (`payment|refund`), `status` (статус mono или `success`/`failure`), `amount_usd Numeric(10,2)`,
  `amount_uah_kop int | None`, `invoice_id str | None` (unique), `card_last4 str | None`, `provider_modified_at
  datetime | None`, `created_at`, `updated_at`.
- Produces: `POST /api/orders/{id}/pay` тело `{method: "card"|"mono", cardId?, promoId?}`; `method="card"` — как в M2
  (заказ оплачен сразу) + `Payment(provider="demo_card", kind="payment", status="success", card_last4)`.
  `method="mono"` → `501` до Task 3.
- Produces: `POST /api/orders/{id}/cancel` → для `demo_card`: `Payment(kind="refund", status="success")`,
  `payment_status="cancelled"`, ответ — заказ; после вылета → `409 "The drone has already left"`; не оплачен → `409`.
  Строка заказа блокируется `FOR UPDATE`, граница — `clock.now() < departs_at`.
- Produces: `GET /api/payments` → `[{id, orderId, trackingNumber, provider, kind, status, amountUsd, amountUah,
  cardLast4, createdAt}]` новые сверху, только свои.
- Produces: `payments.total_usd(order) -> Decimal` (amount − discount + taxes) — общий с Task 3.

- [ ] **Step 1: Падающие тесты** `test_payments.py`:

```python
async def test_card_payment_writes_transaction(client):   # pay method=card → 200; GET /api/payments → 1 запись demo_card success, amountUsd == total
async def test_cancel_before_departure_refunds(client, clock): # +29 с → cancel 200, status "cancelled", refund success; tracking → 409; delivered никогда
async def test_cancel_after_departure_409(client, clock):  # +30 с → 409 "The drone has already left", status in_progress
async def test_cancel_race_with_departure(client, clock):  # cancel ровно на границе: либо cancelled без полёта, либо 409 и полёт (Review Focus 2)
async def test_cancel_foreign_or_unpaid(client):          # чужой заказ → 404; неоплаченный → 409
async def test_payments_isolated(client):                 # B не видит транзакций A
async def test_seed_payments_are_demo_seed(client):       # «Try demo»: оплаченные заказы имеют Payment provider demo_seed
async def test_mono_method_not_yet(client):               # method=mono → 501 (снимается в Task 3)
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** реализовать (промо — как в M2, при отмене не возвращается).
- [ ] **Step 4:** pytest, lint, build, e2e (шторка оплаты шлёт `method: "card"` — минимальная правка `src/api/orders.ts`)
  → PASS. **Step 5: Commit** `feat(backend): transactions, demo card payments and cancel before departure`.

---

### Task 3: 🔒 Оплата через plata by mono

**Blocked by:** Task 2
**Метки:** type:feature

**Files:**
- Create: `backend/app/mono.py`, `backend/tests/test_mono.py`, `tests/e2e/mono_stub.py`
- Modify: `backend/app/payments.py`, `backend/app/routers/payments.py`, `backend/app/routers/orders.py`,
  `backend/app/settings.py`, `backend/app/limits.py` (правило), `backend/app/main.py` (сверка в lifespan),
  `backend/pyproject.toml`/`uv.lock` (`cryptography`), `backend/.env.example`, `playwright.config.ts`, `docs/deploy.md`

**Interfaces:**
- Consumes: `Payment`, `payments.total_usd`, `flight.start` (Tasks 1–2).
- Produces: настройки `mono_token: str = ""`, `mono_api_url: str = "https://api.monobank.ua"`,
  `mono_uah_per_usd: float` (значение по умолчанию — исполнитель, с комментарием). Пустой `mono_token` → `method="mono"`
  отвечает `503 "Payments are not available"`.
- Produces: `mono.create_invoice(amount_kop: int, reference: str, redirect_url: str, webhook_url: str) ->
  tuple[str, str]` (`invoiceId`, `pageUrl`); `mono.invoice_status(invoice_id) -> dict`; `mono.cancel_invoice(invoice_id,
  ext_ref: str) -> dict`; `mono.verify(body: bytes, x_sign: str) -> bool` (ECDSA SHA-256, ключ из `/api/merchant/pubkey`,
  кэш; при неудаче — один раз обновить ключ). HTTP — `urllib` с таймаутом 10 с, как `mail.py`; формат запросов и полей —
  по официальной документации mono (сверить: `invoice/create`, `invoice/status`, `invoice/cancel`, `merchant/pubkey`).
- Produces: `async payments.apply_mono(db, data: dict) -> None` — единственный путь изменения по данным mono
  (вебхук, сверка, проверка после возврата): ищет `Payment` по `invoiceId`; `modifiedDate` старше сохранённого →
  ничего; `success` по оплате → `flight.start` (один раз), промо погашено; `failure|expired` → `payment_status="unpaid"`,
  промо освобождено; `reversed`/успешный возврат → `payment_status="cancelled"`, `Payment(kind="refund")` `success`;
  неуспешный возврат → refund `failure` («Refund failed»), заказ остаётся отменённым.
- Produces: `pay(method="mono")` → `200 {pageUrl}`; `payment_status="pending"`; повтор при живом счёте → тот же
  `pageUrl`; `redirectUrl = {APP_URL}/order/{id}/paid`, `webHookUrl = {APP_URL}/api/payments/mono/webhook`.
  Лимит `mono_invoice`: 10 в час на пользователя и 30 в час на IP.
- Produces: `POST /api/payments/mono/webhook` (через прокси, без сессии): неверная/нет подписи → `400`, иначе
  `apply_mono` и `200`. Тело читается сырыми байтами.
- Produces: `POST /api/orders/{id}/payment/check` (сессия) — если `pending` дольше 15 с, спросить `invoice_status` и
  `apply_mono`; ответ — заказ. `cancel` для `mono`: `cancel_invoice`; ошибка mono → `502 "Could not cancel, try again"`,
  заказ не меняется; принято → `payment_status="cancelling"`.
- Produces: сверка в lifespan: раз в 60 с все `pending`/`cancelling` старше 60 с → `invoice_status` → `apply_mono`;
  сбой пишется в журнал (без токена и тела) и не роняет API.
- Produces: `tests/e2e/mono_stub.py` — FastAPI-заменитель API mono на своём порту (свой ключ ECDSA, генерируется при
  старте): те же 4 метода и страница `/pay/{invoiceId}` с кнопками «Pay»/«Decline», которая шлёт подписанный вебхук на
  `webHookUrl`. В `playwright.config.ts` — отдельный `webServer`, API получает `MONO_API_URL` заменителя и тестовый
  `MONO_TOKEN`.

- [ ] **Step 1: Падающие тесты** `test_mono.py` (HTTP к mono — подмена `urllib` / локальный заменитель; ключ ECDSA
  генерируется в тесте):

```python
async def test_mono_pay_returns_page_and_is_reused(client):   # pageUrl; повторный pay → тот же, 1 вызов create (Review Focus 5)
async def test_amount_in_kopiyky(client):                      # total $12.34 при курсе 41.5 → amount 51211, ccy 980
async def test_webhook_bad_signature_400(client):              # подпись другим ключом / без X-Sign → 400, заказ pending
async def test_webhook_success_starts_flight_once(client):     # success дважды → один flight.start, departs_at не меняется
async def test_webhook_out_of_order(client):                   # success(t2), потом processing(t1) → остаётся paid (Review Focus 1)
async def test_webhook_failure_unpaid_and_promo_released(client) # failure → unpaid, промо снова доступно
async def test_key_rotation_refetch_once(client):              # первый ключ неверный → одно обновление ключа → 200
async def test_cancel_via_mono(client, clock):                 # cancel → cancelling; вебхук reversed → cancelled + refund success
async def test_cancel_mono_error_keeps_order(client, clock):   # mono 500 на cancel → 502, заказ paid, полёт по плану
async def test_refund_failed_kept_cancelled(client, clock):    # итог возврата неуспешен → заказ cancelled, refund failure
async def test_reconcile_picks_stuck_pending(client, clock):   # pending > 60 с, вебхука нет → сверка → paid
async def test_mono_disabled_503(client, monkeypatch):         # mono_token пуст → 503
async def test_invoice_rate_limit(client): ...                 # 11-й счёт за час → 429
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** реализовать; `docs/deploy.md`: `MONO_TOKEN`, `MONO_UAH_PER_USD` в Render,
  где взять тестовый токен (владелец), проверка вебхука через сайт.
- [ ] **Step 4:** pytest, lint, build, e2e → PASS; Docker-образ стартует (`./start-prod.sh`) без `MONO_TOKEN`.
- [ ] **Step 5: Commit** `feat(backend): plata by mono payments with signed webhooks`.

---

### Task 4: 🔒 WebSocket: пропуск, рассылка, доставка

**Blocked by:** Task 1
**Метки:** type:feature

**Files:**
- Create: `backend/app/realtime.py`, `backend/app/routers/realtime.py`, `backend/migrations/versions/0007_realtime_tickets.py`,
  `backend/tests/test_realtime.py`
- Modify: `backend/app/errors.py` (`_Boundaries` для `scope["type"] == "websocket"`), `backend/app/main.py`,
  `backend/app/settings.py`, `backend/app/cleanup.py`, `backend/pyproject.toml`/`uv.lock` (`websockets`)

**Interfaces:**
- Consumes: `flight.state`, `Order.payment_status` (Task 1).
- Produces: настройка `public_ws_url: str = ""` (пусто → `ws://localhost:8000/ws`; на проде — `wss://<Render>/ws`).
- Produces: `POST /api/realtime/ticket` (сессия, через прокси) → `{ticket, url}`; таблица `realtime_tickets`
  (`token_hash`, `user_id`, `expires_at`, `used_at`); чистка старше суток — в `cleanup.run`.
- Produces: `WS /ws?ticket=…`: `_Boundaries` пропускает его без секрета, но проверяет `Origin` (не из
  `ALLOWED_ORIGINS`/`APP_URL` → закрыть кодом 1008 до `accept`); пропуск гасится атомарно (`UPDATE … WHERE used_at IS
  NULL AND expires_at > now RETURNING`); больше 5 соединений пользователя → 1008. IP для лимита по IP на этом пути —
  решает исполнитель (Render ставит свой заголовок; доверять только на `/ws`), лимит — 20 соединений на IP.
- Produces: протокол (JSON, поле `type`). Клиент → сервер: `{"type":"subscribe","orderId"}` (чужой/несуществующий —
  молча игнорируется). Сервер → клиент: `{"type":"tick","orderId","position","progress","stage","eta"}` раз в 1 с по
  подписанным заказам в полёте; `{"type":"event","orderId","event":{at,kind,delayS},"eta"}` в момент события;
  `{"type":"stage","orderId","stage","at"}`; `{"type":"order","orderId","status"}` при смене `payment_status`;
  `{"type":"delivered","orderId","trackingNumber"}` — всем вкладкам пользователя по любому его заказу.
  Pydantic-модели сообщений — в `realtime.py`, попадают в OpenAPI (`gen:api`) как схемы.
- Produces: фоновая задача рассылки в lifespan (одна на процесс): не чаще 1 запроса к БД в секунду на подключённого
  пользователя; падение одного соединения не роняет остальные.

- [ ] **Step 1: Падающие тесты** `test_realtime.py` (Starlette `TestClient.websocket_connect`):

```python
def test_ticket_once_and_expires(client, clock):    # второй вход с тем же пропуском → закрыто; +31 с → закрыто (Review Focus 4)
def test_foreign_origin_rejected(client):           # Origin https://evil.test → закрыто до accept
def test_ws_needs_no_proxy_secret_but_api_does(client, monkeypatch): # PROXY_SECRET задан: /ws с пропуском → открыто; /api/... без секрета → 403
def test_subscribe_only_own_orders(client):         # подписка на чужой заказ → ни одного tick по нему
def test_tick_event_and_delivered(client, clock):   # оплаченный заказ: tick каждые 1 с; при событии — event с выросшим eta; в конце — delivered
def test_order_status_message(client, db):          # payment_status заказа меняется в базе (paid → cancelled) → {"type":"order","status":"cancelled"} в течение 1 с
def test_connection_cap(client):                    # 6-е соединение пользователя → 1008
```

- [ ] **Step 2:** pytest → FAIL. **Step 3:** реализовать. **Step 4:** pytest, lint, build, e2e → PASS; Docker-образ
  стартует, `/ws` принимает соединение (uvicorn с `websockets`).
- [ ] **Step 5: Commit** `feat(backend): realtime flights over WebSocket with one-time tickets`.

---

### Task 5: Макеты оплаты, трекинга с событиями и истории транзакций

**Blocked by:** —
**Метки:** type:design, needs-design

**Files:**
- Create: `docs/design/m4/index.html`, `docs/design/m4/notes.md`

- [ ] **Step 1:** обе темы, кадры 390 px, токены — `docs/design/README.md`, тексты — английский:
  шторка оплаты с выбором способа («plata by mono» + подсказка «Test mode: use card …»; «Saved card» с пометкой, что это
  имитация без списания) и промо; «Confirming payment…» и «Payment didn't go through» (снова «Pay»); трекинг — этап
  «Accepted» с обратным отсчётом до вылета и «Cancel order», подтверждение отмены, состояние «Cancelled»; событие в полёте
  («Headwind, +2 min» / «Holding position, +1 min») и обновлённое «Estimated time»; тост «Delivered» поверх любого
  экрана; история транзакций (оплата/возврат, сумма `$` и ₴, статусы включая «Refund failed») и куда она встроена в
  навигацию (предложение).
- [ ] **Step 2:** публикация координатором владельцу, правки до утверждения; `notes.md` — решения владельца.
- [ ] **Step 3: Commit** `design: M4 payments, flight events and transactions`.

---

### Task 6: Фронтенд: оплата, отмена, история транзакций

**Blocked by:** Task 3, Task 5
**Метки:** type:feature

**Files:**
- Create: `src/app/order/[id]/paid/page.tsx`, `src/components/TransactionsPage/*`, `src/app/(app)/transactions/page.tsx`
  (или путь по макету), `src/api/payments.ts`, `tests/e2e/payments.spec.ts`
- Modify: `src/components/PaymentSheet/*`, `src/components/LiveTrackingPage/*`, `src/api/orders.ts`, `src/api/index.ts`,
  навигация по макету

**Interfaces:**
- Consumes: `pay {method}`, `cancel`, `payment/check`, `GET /api/payments` (Tasks 2–3); заменитель mono (Task 3).

- [ ] **Step 1: Падающие e2e** `payments.spec.ts` (обе темы, 375 px):
  оплата mono → страница заменителя «Pay» → `/order/{id}/paid` «Confirming payment…» → трекинг «Accepted» с отсчётом;
  «Decline» → «Payment didn't go through» и снова «Pay»; оплата картой-имитацией → сразу трекинг; «Cancel order» в
  первые 30 с → «Cancelled», в истории транзакций оплата и возврат; после вылета кнопки нет; история транзакций — суммы
  `$`/₴ и статусы по макету; скриншоты в `test-results/screens/`.
- [ ] **Step 2:** `npm run test:e2e -- payments.spec.ts` → FAIL. **Step 3:** реализовать по макету.
- [ ] **Step 4:** pytest, lint, build, весь e2e → PASS. **Step 5: Commit** `feat: mono payments, cancel and transactions UI`.

---

### Task 7: Фронтенд: real-time трекинг и уведомление о доставке

**Blocked by:** Task 4, Task 5
**Метки:** type:feature

**Files:**
- Create: `src/api/realtime.ts`, `src/components/DeliveredToast/*`, `tests/e2e/realtime.spec.ts`
- Modify: `src/api/tracking.ts`, `src/components/LiveTrackingPage/*`, `src/app/layout.tsx` (или `(app)/layout.tsx`),
  `src/lib/csp.ts`, `src/proxy.ts`

**Interfaces:**
- Consumes: `POST /api/realtime/ticket`, протокол `/ws` (Task 4); `GET /api/orders/{id}/tracking` (Task 1).
- Produces: `realtime.ts` — одно соединение на вкладку: `subscribe(orderId, onMessage) -> () => void`,
  `onDelivered(cb) -> () => void`; при обрыве — опрос `tracking` раз в 2 с и переподключение за новым пропуском с паузой
  1, 2, 4 … до 30 с. CSP `connect-src` += origin WebSocket API, выведенный из `API_URL` на сервере (`https→wss`,
  `http→ws`), без `ws:` целиком в production.

- [ ] **Step 1: Падающие e2e** `realtime.spec.ts`: трекинг получает `tick` по WebSocket (точка движется без запросов
  `tracking`); событие → строка «Headwind, +N min» и выросшее «Estimated time»; WebSocket закрыт (`page.routeWebSocket`
  рвёт соединение) → опрос `tracking` раз в 2 с, затем переподключение; тост «Delivered» на `/profile`, пока заказ
  долетает (`FLIGHT_SCALE` мал); консоль без нарушений CSP; обе темы.
- [ ] **Step 2:** FAIL. **Step 3:** реализовать по макету. **Step 4:** pytest, lint, build, весь e2e → PASS.
- [ ] **Step 5: Commit** `feat: realtime tracking and delivered toast`.

---

### Task 8: 🔒 Выкладка M4 и проверка на проде

**Blocked by:** Task 6, Task 7
**Метки:** type:chore, owner

**Files:**
- Modify: `docs/deploy.md` (чек-лист M4), `docs/security/threat-model.md` (вход `/ws`, вебхук mono, деньги),
  `docs/handover/m4.md` (создать), `README.md`, `docs/spec/roadmap.md`, `CLAUDE.md` (структура)

- [ ] **Step 1 (владелец):** в Render — `MONO_TOKEN` (тестовый), `MONO_UAH_PER_USD`, `PUBLIC_WS_URL`
  (`wss://dronex-api-naxe.onrender.com/ws`); Save and deploy.
- [ ] **Step 2 (координатор, прод):** тело вебхука доходит через сайт байт в байт (подпись сходится); оплата тестовой картой
  mono → «Accepted» → полёт; «Decline» → снова «Pay»; отмена до вылета → «Cancelled», возврат в истории; после вылета —
  нет кнопки, API `409`; `/ws` без пропуска, с использованным пропуском, с чужого `Origin` → отказ; `/api/*` в обход сайта
  по-прежнему `403`; полёт с событием — ETA растёт; тост доставки на другом экране; полёт после сна API доживает до
  «Delivered»; консоль без нарушений CSP; обе темы.
- [ ] **Step 3:** модель угроз, handover M4, README (оплата и real-time), роадмап M4 ✅.
- [ ] **Step 4: Commit** `docs: M4 deploy and prod check`.
