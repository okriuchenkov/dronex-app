# M3b.3: «Try demo» и «Waking up the server…» (#119)

Макет: `index.html` (рамки 390 px, тёмная и светлая темы). Состояния Sign In: normal, focus на Try demo, loading, ошибка 429. Экран пробуждения: поверх Sign In и поверх `/home`, обе темы.

## Решения
- **Try demo** — `Button variant="ghost"` (уже есть), сразу под «Next», тот же размер 54 px. Вторичная, чтобы основным действием оставался вход. Под ней одна строка пояснения 14 px `text-secondary` (как `hint` в TextField): «No sign-up needed: we create a demo account for you.»
- **Loading:** у Try demo спиннер вместо подписи (`aria-busy`), «Next» тоже неактивна (серая), чтобы не отправить две формы.
- **429:** «Too many attempts. Try again in N minutes.» в существующем `.error` (красный `link`, 14 px, `role="alert"`) в конце формы, под пояснением. Для N=1 — «1 minute».
- **Waking up:** полноэкранный `overlay` + размытие фона, по центру карточка `surface` (в светлой — `bg` с рамкой `border`): красный спиннер 44 px, заголовок Kallisto «Waking up the server…», строка «Our free server sleeps when idle. It can take up to a minute to wake up.» Текст на карточке, поэтому контраст не зависит от экрана под ним (≥ 4.5:1 по токенам). `role="status"` + `aria-live="polite"`; фокус и клики под экраном блокируются; закрыть нельзя, исчезает по завершении запроса. `prefers-reduced-motion` — медленный спиннер, как в `Spinner`.

## Компоненты
Переиспользовать: `AuthScreen` (форма и `.error`), `Button` (ghost), `Spinner`. Добавить: оверлей «WakeScreen» (карточка + `Spinner` крупнее). Новых цветов нет.

## Утверждено владельцем (2026-12-15)
Макет утверждён как есть. Решения по открытым вопросам:
- Счётчика секунд и прогресса на экране пробуждения нет — только спиннер и текст.
- Если запрос висит дольше ~90 с — экран пробуждения скрывается и показывается существующий `LoadError` с «Try again»
  (отдельного экрана нет).
