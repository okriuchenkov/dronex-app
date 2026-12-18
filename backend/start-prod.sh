#!/bin/sh
# Production start (Render "Docker Command"): migrate, seed the catalog (shops, promos; no demo user), index the
# delivery rules (a Google failure is logged and the start goes on with full text search), serve on $PORT.
set -e
alembic upgrade head
python -m app.seed --catalog
python -m app.rules || echo "rules index failed, starting without it"  # the rules search must never block the API
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers --ws-max-size 4096  # /ws takes only short subscribe messages
