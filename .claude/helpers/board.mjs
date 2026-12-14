#!/usr/bin/env node
// Board CLI for agents:
//   node .claude/helpers/board.mjs next <dev|review|qa|design>   -> prints the next issue as JSON (or null)
//   node .claude/helpers/board.mjs move <issue> <status>  -> sets the Status field
//   node .claude/helpers/board.mjs show <issue>           -> prints the item as JSON
//   node .claude/helpers/board.mjs init                   -> caches project/Status ids in .github/project-board.json
// GitHub rate-limits Projects queries hard, so `move` uses cached ids and one small lookup per call.
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { findItemId, findOption, itemIdForProject, pickNext, statusOptionId } from './board-core.mjs'

const configUrl = new URL('../../.github/project-board.json', import.meta.url)
const config = JSON.parse(readFileSync(configUrl, 'utf8'))
const project = [String(config.projectNumber), '--owner', config.owner]
const gh = (args) => JSON.parse(execFileSync('gh', [...args, '--format', 'json'], { encoding: 'utf8' }))
const sleep = (ms) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)

const items = () => gh(['project', 'item-list', ...project, '--limit', '1000']).items

function issueProjectItems(issueNumber) {
  const [owner, name] = config.repo.split('/')
  const query = `query($owner: String!, $name: String!, $number: Int!) {
    repository(owner: $owner, name: $name) {
      issue(number: $number) { projectItems(first: 10) { nodes { id project { number } } } }
    }
  }`
  const out = execFileSync('gh', ['api', 'graphql', '-f', `query=${query}`, '-f', `owner=${owner}`,
    '-f', `name=${name}`, '-F', `number=${issueNumber}`], { encoding: 'utf8' })
  return JSON.parse(out).data.repository.issue.projectItems.nodes
}

// A freshly added item can take a few seconds to become visible.
function itemIdWithRetry(issueNumber, attempts = 3) {
  for (let i = 1; ; i++) {
    try {
      return itemIdForProject(issueProjectItems(issueNumber), config.projectNumber)
    } catch (error) {
      if (i >= attempts) throw error
      sleep(3000)
    }
  }
}

const [command, ...args] = process.argv.slice(2)

if (command === 'next') {
  console.log(JSON.stringify(pickNext(items(), args[0]), null, 2))
} else if (command === 'move') {
  const [issue, ...statusWords] = args
  const status = statusWords.join(' ')
  const optionId = statusOptionId(config, status)
  execFileSync('gh', ['project', 'item-edit', '--id', itemIdWithRetry(Number(issue)),
    '--project-id', config.projectId, '--field-id', config.statusField.id, '--single-select-option-id', optionId])
  console.log(`#${issue} → ${status}`)
} else if (command === 'show') {
  const all = items()
  console.log(JSON.stringify(all.find((i) => i.id === findItemId(all, Number(args[0]))), null, 2))
} else if (command === 'init') {
  const fields = gh(['project', 'field-list', ...project]).fields
  const statusField = fields.find((f) => f.name === 'Status')
  const options = Object.fromEntries(
    statusField.options.map((o) => [o.name, findOption(fields, 'Status', o.name).optionId]),
  )
  const next = {
    ...config,
    projectId: gh(['project', 'view', ...project]).id,
    statusField: { id: statusField.id, options },
  }
  writeFileSync(configUrl, JSON.stringify(next, null, 2) + '\n')
  console.log(`Cached ${Object.keys(options).length} Status options in .github/project-board.json`)
} else {
  console.error('Usage: board.mjs next <dev|review|qa|design> | move <issue> <status> | show <issue> | init')
  process.exit(1)
}
