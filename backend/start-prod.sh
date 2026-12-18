#!/bin/sh
# Production start (Render "Docker Command"): migrate, create the checkpoint tables, seed the catalog (shops, promos; no demo user), index the
# delivery rules (a Google failure is logged and the start goes on with full text search), serve on $PORT.
# Each step prints "start: <UTC time> <step>" first, so the Render log shows where a start hangs.
set -e
step() { echo "start: $(date -u +%H:%M:%S) $1"; }
step migrate
alembic upgrade head
step checkpoints
python -m app.assistant_actions  # the LangGraph checkpointer's own tables (not in Alembic)
step catalog
python -m app.seed --catalog
step rules
python -m app.rules || echo "rules index failed, starting without it"  # the rules search must never block the API
step serve
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers --ws-max-size 4096  # /ws takes only short subscribe messages
