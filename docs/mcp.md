# MCP server for local use

`backend/app/mcp_server.py` lets Claude Desktop or Claude Code ask about the orders of one user of your **local**
database. It talks over stdio (it opens no port) and is read-only.

## Connect

You need the local database running with demo data and the backend's usual settings (`backend/.env`, found by
`app/envfile.py`). Pick the user by e-mail; use a demo account ("Try demo" creates one) or any local user.

Claude Code:

```bash
claude mcp add dronex -e DRONEX_MCP_USER=you@example.com -- \
  uv run --directory /absolute/path/to/dronex-app/backend python -m app.mcp_server
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "dronex": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/dronex-app/backend", "python", "-m", "app.mcp_server"],
      "env": { "DRONEX_MCP_USER": "you@example.com" }
    }
  }
}
```

An unknown e-mail (or no `DRONEX_MCP_USER`) stops the server with a message saying so. Times are shown in UTC.

## What it can do

The assistant's read-only tools, for that user only:

| Tool | Answers |
| --- | --- |
| `list_orders` | the user's orders, newest first, optionally by status |
| `get_order_tracking` | one order's stage, progress, ETA, delays, drone |
| `get_order_payments` | one order's payments and refunds |
| `list_promos` | the promos valid today and whether they were used |
| `cancellation_status` | whether an order can be cancelled now, and why not |
| `search_rules` | the sections of the delivery rules that answer a question |

## Why it is read-only

- The chat's two actions (change an address, cancel orders) need the user's button on a card. There is no button
  in Claude Desktop, so the proposal tools are not offered at all.
- Every tool except `search_rules` runs in a `SET TRANSACTION READ ONLY` transaction: the database refuses a write even
  if a tool had a bug. `search_rules` is the exception: it opens its own session and only runs SELECTs on the rules table.
- No tool takes a user id. The user is fixed at start by `DRONEX_MCP_USER`, and every query is filtered by it, so a
  foreign order is "not found".
- `mcp` is in the `dev` dependency group only. The production image (`uv sync --no-dev`) does not contain it, and
  the API never imports `app.mcp_server`.

Point it only at a local database: a client that can read orders can read whatever that database holds.
