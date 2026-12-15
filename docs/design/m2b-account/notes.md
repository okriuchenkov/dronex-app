# M2b.4: макеты «New password» и «Current password» (#88)

`index.html` — 9 состояний x 2 темы, рамка 390 px. Генерируется вручную из токенов `docs/design/README.md`, внешних ресурсов нет.

## Состояния
1-4. `/restore/new`: пусто (Save неактивна, серая); ввод с фокусом (красная кнопка); пароль показан (глаз); загрузка (спиннер в кнопке).
5. `/restore/new`: ошибка поля `Password must be at least 8 characters` (рамка и текст `link`).
6. Неверная ссылка: `This link is invalid or expired` + ссылка `Request a new link` (ведёт на `/restore`); форма скрыта.
7-9. Edit Profile при изменённом e-mail: поле `Current password` (пусто, Save неактивна; ввод с фокусом; ошибка `Wrong password`).

## Решения
- `/restore/new` — тот же `AuthScreen`: заголовок «New / password» в две строки, как «Restore / the password», футер «Remembered the password · Return» как на `/restore`. Поле — `PasswordField` с `autoComplete="new-password"`, плейсхолдер `New password` (сейчас `PasswordField` жёстко ставит `Password` — нужен проп `placeholder`; для профиля тоже `Current password`).
- Кнопка `Save` неактивна, пока поле пусто (как `Send` на `/restore`).
- Неверная ссылка: заголовок и футер те же, вместо формы `.status` + `.note` + ссылка `.link` (стили из `AuthScreen.module.css`).
- Профиль: поле `Current password` — `TextField` в `.labelled` с видимой подписью, как Name и E-mail; появляется под E-mail только при изменённом адресе; кнопка `Save changes` неактивна, пока оно пусто. Глаз показать/скрыть — как в `PasswordField`.
- Ошибка — стандартная для `TextField` (`error`), без нового стиля. Контраст: токены из README.
- Новые компоненты не нужны: `AuthScreen`, `PasswordField` (+проп placeholder), `TextField`, `Button`, `AppHeader`.

## Открытые вопросы владельцу
1. Подпись под `.status` в экране 6 (`Password recovery links work once and for 30 minutes.`) — моя формулировка по спецификации (срок 30 min). Оставить или убрать?
2. Нужен ли hint в профиле («Enter your password to confirm the new e-mail»)? В макете нет, чтобы не выдумывать.
3. Поле пароля на `/restore/new`: нужна ли подсказка про минимум 8 символов заранее (сейчас только как ошибка)?
