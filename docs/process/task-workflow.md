# Task process (GitHub Projects + agents)

The board: GitHub Projects ["Dronex"](https://github.com/users/okriuchenkov/projects/2) (the number and the repository are in `.github/project-board.json`).
Agents work with the board through the `board` MCP server (`.mcp.json` → `.claude/helpers/board-mcp.mjs`): the tools
`board_next` (role), `board_show` (issue) and `board_move` (issue, status; the status is checked against the list of board statuses).
Statuses are changed only with `board_move`, or with the command below.

## Statuses and who changes them

| From → To | Who | When |
|---|---|---|
| — → Backlog | task-planner | the issue was created from the plan |
| Backlog → Ready | task-planner / coordinator | the description is complete, dependencies are clear |
| Ready → In Progress | dev-agent | took the task (label `agent:dev`, comment) |
| In Progress → In Review | dev-agent | the PR is open with `Closes #N`, local checks are green |
| In Review → Testing | review-agent | the review has no blocking remarks |
| In Review → Ready | review-agent | changes needed, remarks left in the PR |
| Testing → Ready to Merge | qa-agent | all acceptance criteria are checked |
| Testing → Ready | qa-agent | a bug was found, reproduction steps in the issue |
| Ready to Merge → Done | coordinator | `gh pr merge --squash --delete-branch` on its own, after review and QA, without asking the owner; then reports (owner's decision 2026-12-15) |
| any → Blocked | any agent | the owner, a secret or an external step is needed (write the reason in a comment) |

## Helper commands

The same actions from the shell, for people and as a fallback; `init` exists only here.

```bash
node .claude/helpers/board.mjs next dev       # the next task in Ready (or null)
node .claude/helpers/board.mjs next review    # the next one in In Review
node .claude/helpers/board.mjs next qa        # the next one in Testing
node .claude/helpers/board.mjs next design    # the next one with the needs-design label
node .claude/helpers/board.mjs move 12 "In Review"
node .claude/helpers/board.mjs show 12
node .claude/helpers/board.mjs init          # re-cache ids after the board statuses change
```

`next` returns the task with the lowest number whose `Blocked by: #…` are all already in Done.
It skips tasks with the `owner` label.

GitHub strictly limits the rate of requests to Projects. That is why `move` takes the project and status ids
from `.github/project-board.json` (cached by `init`). Do not call `next`/`show` in a loop:
if the coordinator gave you a task number, work with it.

## Rules

- One task — one branch `m<milestone>/<number>-<slug>` from `main` — one PR with `Closes #<number>`.
- We do not push to `main` directly; everything goes through a PR.
- Agents do not take tasks with the `owner` label. Tasks of `type:rollout` (rollout to production) are done only by the coordinator together with the owner.
- A task that returned to Ready continues in the same branch and the same PR. First read all
  the comments in the issue and the PR.
- TDD is mandatory. Checks before a PR: `npm run lint`, `npm run build`, and e2e for the spec files that cover the
  change (Playwright, 375 px; screen screenshots — in `test-results/screens/`). e2e runs against the built app
  (`PW_DEV=1` — against `next dev`, for debugging). Every test runs in the dark theme; a test that calls `shot(...)`
  carries `{ tag: '@screens' }` and also runs in the light one (`shot` fails without the tag); one theme —
  `--project=dark` or `--project=light`. The full e2e and the full pytest run only in CI
  on GitHub, never locally, whatever the change touches (owner's decision 2026-12-19): locally run only the e2e specs
  and the pytest files that cover the change. Review and QA rely on CI for the full suites and run only the tests
  they need.
  Before changing a status — `verification-before-completion`: the commands were run, their output is attached as a comment.
- Each agent writes a comment in the issue when taking a task and when handing it on.
  Role prefix: `🎨 design-agent`, `🛠 dev-agent`, `🔍 review-agent`, `🧪 qa-agent`.
- Secrets are not committed. Payments — only in test mode.

## Design

The approved screens from Figma — `docs/design/screens/*.png`. If a task needs a screen that is not there,
task-planner sets the `needs-design` label; while it is present, dev-agent does not take the task.

1. `design-agent` takes the task (`board_next` with `role: design`), makes HTML mockups in `docs/design/<N>-<slug>/`
   (390 px, dark and light themes, all states, tokens from `docs/design/README.md`, style — as in `screens/`)
   and opens a PR with `Refs #N`. It puts `design:review` on the issue.
2. The coordinator publishes `index.html` to the owner as a private page (Artifact) and sends the link.
3. The owner approves the mockup or asks for changes. design-agent makes the changes in the same branch.
4. After approval the coordinator merges the mockup PR, removes `needs-design` and `design:review`,
   sets `design:approved` and adds a link to `docs/design/<N>-<slug>/` to the issue. From that
   moment dev-agent takes the task and builds it from the mockup. Deviations from the mockup — only with the owner's consent.

## Launch

1. The spec (`docs/spec/`) and the milestone plan (`docs/plans/<date>-m<N>-<slug>.md`, heading `# M<N>: <name>`) —
   the coordinator together with the owner.
2. Slicing the milestone: the `task-planner` agent, with the path to the plan as input. It creates the milestone `M<N>: <name>`
   and the label `m<N>` itself if they do not exist yet.
3. The loop: the coordinator (the main session) launches `dev-agent`, up to 3 in parallel on independent tasks.
   `dev-agent`, `qa-agent` and `design-agent` are declared with `isolation: worktree` — every launch gets its own worktree
   in `.claude/worktrees/` and does not touch other branches. `review-agent` also works in its own copy: `uv sync`, its own databases `dronex_test_<h>` and `dronex_e2e_<h>`, as in its instructions.
   Then, as tasks appear in the queues, `review-agent` and `qa-agent` are launched.
4. Tasks in Ready to Merge are merged by the coordinator itself (without asking the owner), who then reports. After the merge the coordinator removes the worktrees of that task's agents (`git worktree remove .claude/worktrees/<agent-…>`, each about 1 GB with `node_modules`, `.venv` and `.next`); the owner deletes the local branches. Ask the owner only about new packages, data deletion, secrets and changes outside the task.
5. Checks before a PR are local: `docker compose up -d db && cd backend && uv run pytest tests/<file>.py` for the affected files, then `npm run lint && npm run build` and the affected e2e specs (`npm run test:e2e -- tests/e2e/<spec>.ts`). CI (GitHub Actions, `.github/workflows/ci.yml`, checks `backend` and `web`) is the merge gate. Local checks before the PR stay; after the push dev-agent waits for green `backend` and `web` (`gh pr checks <PR> --watch`) before moving to In Review; review and QA look at the checks; the coordinator merges only with both checks green.
