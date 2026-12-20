#!/bin/sh
# Production start (Render "Docker Command"): migrate, seed the catalog (shops, promos; no demo user), index the
# delivery rules (a Google failure is logged and the start goes on with full text search), serve on $PORT.
# Each step prints "start: <UTC time> <step>" first, so the Render log shows where a start hangs.
set -e
step() { echo "start: $(date -u +%H:%M:%S) $1"; }
step migrate
alembic upgrade head
step catalog
python -m app.seed --catalog
step rules
python -m app.rules || echo "rules index failed, starting without it"  # the rules search must never block the API
step serve
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers --ws-max-size 4096 --timeout-keep-alive 65  # /ws takes only short subscribe messages; 65 s > the proxy's 5 s idle socket, so it never reuses a socket uvicorn is closing (#352)
