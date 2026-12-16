#!/usr/bin/env node
// PreToolUse guard: keeps .env secrets out of agent context and docker compose away from the owner's containers.
// Exit 2 blocks the tool call; whatever goes to stderr is shown to the agent.
import path from 'node:path'

const SECRET_ENV = /^\.env(\.[\w-]+)*$/
const DOCKER_COMPOSE = /\bdocker[\s-]+compose\b/

const ENV_BLOCKED =
  'Reading .env files is blocked: secrets stay out of agent context. Use backend/.env.example for variable names.'
const COMPOSE_BLOCKED =
  'docker compose is blocked: the containers belong to the owner. Use tests/e2e/e2e_db.py for a temporary database.'

const isSecretEnv = (p) => {
  if (typeof p !== 'string') return false
  const name = path.basename(p)
  return SECRET_ENV.test(name) && name !== '.env.example'
}
const words = (cmd) => cmd.match(/[^\s'";|&<>()]+/g) ?? []

// Why the call must be blocked, or null if it may run.
function blockReason(tool, input) {
  switch (tool) {
    case 'Read':
      return isSecretEnv(input.file_path) ? ENV_BLOCKED : null
    case 'Grep':
      return isSecretEnv(input.path) ? ENV_BLOCKED : null
    case 'Bash':
      if (DOCKER_COMPOSE.test(input.command)) return COMPOSE_BLOCKED
      return words(input.command).some(isSecretEnv) ? ENV_BLOCKED : null
    default:
      return null
  }
}

let raw = ''
process.stdin.on('data', (chunk) => (raw += chunk))
process.stdin.on('end', () => {
  const { tool_name, tool_input = {} } = JSON.parse(raw)
  const reason = blockReason(tool_name, tool_input)
  if (reason) {
    console.error(reason)
    process.exit(2)
  }
})