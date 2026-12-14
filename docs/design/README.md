# Дизайн Dronex — источник правды

- **`screens/*.png` — основной источник**: каждый экран отдельно, вырезан из «Dronex UI Design.pdf» в 2x
  (рамка 390×852 pt → 780×1704 px). Имя: `<NN>-<экран>-<dark|light>.png`.
- `ui-overview.jpg` — обзор всех экранов на одном листе (мелко, только для навигации).
- `colors.pdf` — палитры тёмной и светлой темы.

## Файлы экранов

| Файлы | Экран | Темы |
|---|---|---|
| `01-onboarding` | онбординг, Get started | dark |
| `02-sign-in`, `03-create-account`, `04-restore-password` | вход, регистрация, восстановление | dark, light |
| `05-language` | выбор языка (поиск, список с флагами) | dark, light |
| `10-home` | главная целиком (скролл) | dark, light |
| `10-home-tabbar` | главная с плавающей нижней панелью: Home · Promo · Profile | dark, light |
| `10-home-swipe-cancel` | свайп по «Expecting payment» → кнопка Cancel | dark, light |
| `11-menu` | боковое меню: аватар, город, Dark theme, Home page, Support, Settings, Rate Us, Log out | dark, light |
| `12-payment` | шторка оплаты: карта, CVV, промокод, сумма, налоги, Pay | dark, light |
| `20-tracking-map`, `21-tracking-steps` | живая карта с маршрутом; развёрнутая шторка с этапами | только dark |
| `30-profile` … `35-add-card` | профиль, редактирование, без карт, редактирование карт, Top-up + Face ID, добавление карты | dark, light |
| `40-notifications`, `41-notifications-mockup` | уведомления (второй — фото-мокап) | только dark |
| `50-promo`, `51-promo-payment` | промо-скидки партнёров; оплата с промо | только dark |

## Экраны (по смыслу)

1. **Регистрация** — онбординг («Delivering your mail with the power of flight», Get started), Sign in, Create account,
   Restore the password, выбор языка. Вход через Facebook / Google.
2. **Главная** — поиск по трек-номеру, «Expecting payment», «Current activity», «Tracking history»; боковое меню
   (Home page, Support, Settings, Rate Us, Log out, переключатель темы); оплата посылки (карта, промокод, сумма, налоги).
3. **Tracking** — живая карта с маршрутом дрона, расчётное время, этапы: Accepted → Sent → Arriving → Completed / Delivered.
4. **User page** — профиль, редактирование, банковские карты (добавить, пополнить, разблокировка Face ID).
5. **Notifications** — список уведомлений о доставке.
6. **Promo** — промо-скидки партнёров на доставку.

Каждый экран — в тёмной и светлой теме (для tracking, notifications, promo светлых макетов нет — строим по токенам).
Макеты нарисованы под ширину **390 pt** (iPhone 14); приложение должно корректно выглядеть от 375 до 430 px.

## Токены (сняты пипеткой с `screens/*.png`; CSS-переменные — `src/app/tokens.css`)

| Роль (`--color-…`) | Тёмная | Светлая |
|---|---|---|
| `accent` (кнопки, активное) | `#BA1B1D` | `#BA1B1D` |
| `accent-pressed` | `#7D1213` | `#7D1213` |
| `on-accent` | `#FFFFFF` | `#FFFFFF` |
| `bg` | `#101010` | `#FFFFFF` |
| `surface` (карточки, поля) | `#323334` | `#F1F1F1` |
| `surface-2` | `#404040` | `#FFFFFF` |
| `text` | `#FFFFFF` | `#101010` |
| `text-secondary` | `#B3B3B3` (было `#A9A9A9`; решение владельца 2026-12-14: дата на карточках `surface-2` ≈ 4.9:1) | `#595959` |
| `link` (ссылки, рамка ошибки) | `#FF6B6D` | `#BA1B1D` |
| `border` | `#404040` | `#DDDDDD` |
| `success` («Connected») | `#3FB950` | `#008000` |
| `chip` (плашка времени в ParcelCard) | `#595959` | `#FFFFFF` |
| `overlay` | `rgb(0 0 0 / 60%)` | `rgb(0 0 0 / 40%)` |

Вторичный текст и `link` светлее/темнее макета ради контраста ≥ 4.5:1 (решение владельца 2026-12-14): `#8C8C8C` и `#BA1B1D` на тёмных карточках не читаются.

Решение владельца 2026-12-14: `success` в тёмной теме `#3FB950` (контраст на surface ≥ 4.5:1); новый токен `chip` (светлое значение снято пипеткой с `10-home-light.png`); неактивная кнопка — серая (фон `surface`, текст `text-secondary`), спиннер загрузки остаётся красным.

Радиусы: `--radius-s` 6, `--radius-m` 10, `--radius-l` 20, `--radius-pill` 60 px. Образцы — страница `/design-system`.

Шрифты: **Kallisto** (`public/fonts/kallisto.otf`) — заголовки; **Inter** — основной текст (бесплатная замена Forma DJR Micro из макета).
Иконки — `public/*.svg`. Логотип — `public/logo.png`.

Перед работой над экраном открой его PNG из `screens/`, новые цвета не придумывай. Если чего-то нет в макете — открытый вопрос владельцу.
