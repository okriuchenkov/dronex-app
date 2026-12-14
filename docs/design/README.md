# Дизайн Dronex — источник правды

- `ui-overview.jpg` — все экраны из Figma (экспорт «Dronex UI Design.pdf»).
- `colors.pdf` — палитры тёмной и светлой темы.

## Экраны (по ui-overview.jpg)

1. **Регистрация** — онбординг («Delivering your mail with the power of flight», Get started), Sign in, Create account,
   Restore the password, выбор языка. Вход через Facebook / Google.
2. **Главная** — поиск по трек-номеру, «Expecting payment», «Current activity», «Tracking history»; боковое меню
   (Home page, Support, Settings, Rate Us, Log out, переключатель темы); оплата посылки (карта, промокод, сумма, налоги).
3. **Tracking** — живая карта с маршрутом дрона, расчётное время, этапы: Accepted → Sent → Arriving → Completed / Delivered.
4. **User page** — профиль, редактирование, банковские карты (добавить, пополнить, разблокировка Face ID).
5. **Notifications** — список уведомлений о доставке.
6. **Promo** — промо-скидки партнёров на доставку.

Каждый экран — в тёмной и светлой теме. Основной формат — мобильный (375 px).

## Токены (из `colors.pdf` и текущего кода; роли сопоставлены предварительно — уточнить по Figma)

| Роль | Тёмная | Светлая |
|---|---|---|
| Акцент (кнопки, активное) | `#BA1B1D` | `#BA1B1D` |
| Фон | `#101010` | `#FFFFFF` |
| Поверхность (карточки, поля) | `#323334` | `#F0F0F0` |
| Поверхность 2 | `#3C3D3E` | `#FFFFFF` |
| Текст основной | `#FFFFFF` | `#101010` |
| Текст вторичный | `#8C8C8C` | `#595959` |
| Акцент hover/pressed | `#7D1213` | `#7D1213` |

Шрифт: **Kallisto** (`public/fonts/kallisto.otf`) для всего интерфейса.
Иконки — `public/*.svg`. Логотип — `public/logo.png`.

Перед новыми экранами сверяйся с `ui-overview.jpg`, новые цвета не придумывай. Если чего-то нет в макете — открытый вопрос владельцу.
