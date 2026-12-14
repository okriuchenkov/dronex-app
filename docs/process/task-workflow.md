# Процесс ведения задач (GitHub Projects + агенты)

Доска: GitHub Projects [«Dronex»](https://github.com/users/okriuchenkov/projects/2) (номер и репозиторий — в `.github/project-board.json`).
Статусы меняются только командой `node .claude/helpers/board.mjs move <issue> "<Status>"`.

## Статусы и кто их меняет

| Из → В | Кто | Когда |
|---|---|---|
| — → Backlog | task-planner | issue создан по плану |
| Backlog → Ready | task-planner / координатор | описание полное, зависимости понятны |
| Ready → In Progress | dev-agent | взял задачу (метка `agent:dev`, комментарий) |
| In Progress → In Review | dev-agent | PR открыт с `Closes #N`, локальные проверки зелёные |
| In Review → Testing | review-agent | в ревью нет блокирующих замечаний |
| In Review → Ready | review-agent | нужны правки, замечания оставлены в PR |
| Testing → Ready to Merge | qa-agent | все критерии приёмки проверены |
| Testing → Ready | qa-agent | найден баг, шаги воспроизведения в issue |
| Ready to Merge → Done | координатор | `gh pr merge --squash --delete-branch` с разрешения владельца |
| любой → Blocked | любой агент | нужен владелец, секрет или внешний шаг (причину написать в комментарии) |

## Команды хелпера

```bash
node .claude/helpers/board.mjs next dev       # следующая задача в Ready (или null)
node .claude/helpers/board.mjs next review    # следующая в In Review
node .claude/helpers/board.mjs next qa        # следующая в Testing
node .claude/helpers/board.mjs move 12 "In Review"
node .claude/helpers/board.mjs show 12
node .claude/helpers/board.mjs init          # перекэшировать id после изменения статусов доски
```

`next` возвращает задачу с наименьшим номером, у которой все `Blocked by: #…` уже в Done.
Задачи с меткой `owner` он пропускает.

GitHub жёстко ограничивает частоту запросов к Projects. Поэтому `move` берёт id проекта и статусов
из `.github/project-board.json` (их кэширует `init`). Не вызывайте `next`/`show` в цикле:
если координатор передал номер задачи, работайте с ним.

## Правила

- Одна задача — одна ветка `m<веха>/<номер>-<slug>` от `main` — один PR с `Closes #<номер>`.
- В `main` напрямую не пушим, всё идёт через PR.
- Задачи с меткой `owner` агенты не берут. Задачи `type:rollout` (выкатка на прод) делает только координатор вместе с владельцем.
- Задача, вернувшаяся в Ready, продолжается в той же ветке и том же PR. Сначала прочитать все
  комментарии в issue и PR.
- TDD обязателен. Проверки перед PR: `npm run lint`, `npm run build`, `npm run test:e2e` (Playwright, 375 px;
  скриншоты экранов — в `test-results/screens/`).
  Перед сменой статуса — `verification-before-completion`: команды запущены, их вывод приложен комментарием.
- Каждый агент пишет в issue комментарий, когда берёт задачу и когда передаёт её дальше.
  Префикс роли: `🛠 dev-agent`, `🔍 review-agent`, `🧪 qa-agent`.
- Секреты не коммитятся. Платежи — только в тестовом режиме.

## Дизайн

Макеты уже есть (экспорт из Figma, см. `docs/design/README.md`), отдельной роли дизайнера нет.
Если задаче нужен экран, которого в макетах нет, task-planner оставляет её в Backlog с вопросом владельцу.

## Запуск

1. Спецификация (`docs/spec/`) и план вехи (`docs/plans/<дата>-m<N>-<slug>.md`, заголовок `# M<N>: <название>`) —
   координатор вместе с владельцем.
2. Нарезать веху: агент `task-planner`, на вход — путь к плану. Он сам создаёт milestone `M<N>: <название>`
   и метку `m<N>`, если их ещё нет.
3. Цикл: координатор (основная сессия) запускает `dev-agent`, до 3 параллельно на независимых задачах.
   `dev-agent` и `qa-agent` объявлены с `isolation: worktree` — каждый запуск получает свой worktree
   в `.claude/worktrees/` и не трогает чужие ветки. `review-agent` читает только `gh pr diff`, ему worktree не нужен.
   Затем по мере появления задач в очередях запускаются `review-agent` и `qa-agent`.
4. Задачи в Ready to Merge координатор вливает после подтверждения владельца.
