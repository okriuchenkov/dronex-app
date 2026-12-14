// Pure logic for the GitHub Projects board; the gh CLI wrapper lives in board.mjs.

// Owner and production-rollout tasks are never picked up by agents.
const SKIP_LABELS = ['owner', 'type:rollout']

const labelsOf = (item) => item.labels ?? []
const has = (item, label) => labelsOf(item).includes(label)

// Which items each role may take. Design work can start before code blockers are
// done, so only the code roles wait for "Blocked by".
const ROLES = {
  dev: { accepts: (i) => i.status === 'Ready' && !has(i, 'needs-design'), waitsForBlockers: true },
  review: { accepts: (i) => i.status === 'In Review', waitsForBlockers: true },
  qa: { accepts: (i) => i.status === 'Testing', waitsForBlockers: true },
  design: {
    accepts: (i) => ['Backlog', 'Ready'].includes(i.status) && has(i, 'needs-design') && !has(i, 'design:review'),
    waitsForBlockers: false,
  },
}

export function parseBlockers(body) {
  const line = /^Blocked by:\s*(.+)$/im.exec(body ?? '')
  if (!line) return []
  return [...line[1].matchAll(/#(\d+)/g)].map((m) => Number(m[1]))
}

const isIssue = (item) => item.content?.type === 'Issue'

export function pickNext(items, role) {
  const spec = ROLES[role]
  if (!spec) throw new Error(`Unknown role: ${role}`)
  const statusByNumber = new Map(items.filter(isIssue).map((i) => [i.content.number, i.status]))
  const candidates = items
    .filter((i) => isIssue(i) && spec.accepts(i) && !labelsOf(i).some((l) => SKIP_LABELS.includes(l)))
    .filter(
      (i) =>
        !spec.waitsForBlockers || parseBlockers(i.content.body).every((n) => statusByNumber.get(n) === 'Done'),
    )
    .sort((a, b) => a.content.number - b.content.number)
  return candidates[0] ?? null
}

export function findOption(fields, fieldName, optionName) {
  const field = fields.find((f) => f.name === fieldName)
  if (!field) throw new Error(`Unknown field: ${fieldName}`)
  const option = (field.options ?? []).find((o) => o.name === optionName)
  if (!option) throw new Error(`Unknown ${fieldName} option: ${optionName}`)
  return { fieldId: field.id, optionId: option.id }
}

export function findItemId(items, issueNumber) {
  const item = items.find((i) => isIssue(i) && i.content.number === issueNumber)
  if (!item) throw new Error(`Issue #${issueNumber} is not on the board`)
  return item.id
}

// nodes = issue.projectItems.nodes from GraphQL; an issue can sit on several projects.
export function itemIdForProject(nodes, projectNumber) {
  const item = nodes.find((n) => n.project?.number === projectNumber)
  if (!item) throw new Error(`Issue is not on project #${projectNumber}`)
  return item.id
}

export function statusOptionId(config, statusName) {
  const options = config.statusField?.options
  if (!options) throw new Error('Status field ids are not cached; run `node .claude/helpers/board.mjs init`')
  const id = options[statusName]
  if (!id) throw new Error(`Unknown Status option: ${statusName}`)
  return id
}
