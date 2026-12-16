#!/usr/bin/env node
// MCP server (stdio) exposing the project board as tools.
import readline from 'node:readline'
import { fileURLToPath } from 'node:url'
import { execFileSync } from 'node:child_process'

const BOARD = fileURLToPath(new URL('./board.mjs', import.meta.url))
const TOOLS = [
  {
    name: 'board_next',
    description: 'Returns the next issue for a role from the GitHub Projects board, as JSON, or null if there is none. Use when an agent starts work and needs its next task.',
    inputSchema: {
      type: 'object',
      properties: { role: { type: 'string', enum: ['dev', 'review', 'qa', 'design'] } },
      required: ['role'],
    },
  },
  {
    name: 'board_show',
    description: "Use to read one issue's status, labels and body by its number",
    inputSchema: {
      type: 'object',
      properties: { issue: { type: 'integer' } },
      required: ['issue'],
    },
  },
  {
    name: 'board_move',
    description: 'Moves an issue to another status on the board (this changes the board). Use when a role finishes its step: dev → In Review, review → Testing or Ready, qa → Ready to Merge or Ready',
    inputSchema: {
      type: 'object',
      properties: {
        issue: { type: 'integer' }, status: {
          type: 'string', enum: ['Backlog', 'Ready', 'In Progress', 'In Review', 'Testing', 'Ready to Merge', 'Done', 'Blocked'],
        },
      },
      required: ['issue', 'status'],
    },
  },
]

const send = (msg) => process.stdout.write(JSON.stringify({ jsonrpc: '2.0', ...msg }) + '\n')

function handle(method, params) {
  switch (method) {
    case 'initialize':
      return { protocolVersion: params.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: 'board', version: '0.1.0' } }
    case 'tools/list':
      return { tools: TOOLS }
    case 'tools/call':
      return callTool(params.name, params.arguments)
    default:
      return undefined
  }
}

// Arguments for board.mjs, or undefined for an unknown tool.
function boardArgs(name, { role, issue, status } = {}) {
  switch (name) {
    case 'board_next':
      return ['next', role]
    case 'board_show':
      return ['show', String(issue)]
    case 'board_move':
      return ['move', String(issue), status]
    default:
      return undefined
  }
}

const text = (output, isError = false) => ({ content: [{ type: 'text', text: output }], isError })

// ponytail: execFileSync blocks the server until GitHub answers; fine for one agent at a time.
function callTool(name, args) {
  const cli = boardArgs(name, args)
  if (!cli) throw { code: -32602, message: `Unknown tool: ${name}` }
  try {
    // stderr is piped, so board.mjs errors come back to the agent instead of the server's own stderr.
    return text(execFileSync('node', [BOARD, ...cli], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }))
  } catch (error) {
    // A failed board.mjs prints a stack trace: the agent needs only its "Error: ..." line.
    const reason = error.stderr?.match(/^\w*Error: .*$/m)?.[0] ?? error.message
    return text(reason, true)
  }
}

for await (const line of readline.createInterface({ input: process.stdin })) {
  const { id, method, params } = JSON.parse(line)
  if (id === undefined) continue // a notification: no reply

  try {
    const result = handle(method, params)
    send(result ? { id, result } : { id, error: { code: -32601, message: `Method not found: ${method}` } })
  } catch (error) {
    send({ id, error: { code: error.code ?? -32603, message: error.message } })
  }
}
