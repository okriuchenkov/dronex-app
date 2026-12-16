#!/bin/sh
# Production start (Render "Docker Command"): migrate, seed the catalog (shops, promos; no demo user), serve on $PORT.
set -e
alembic upgrade head
python -m app.seed --catalog
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers --ws-max-size 4096  # /ws takes only short subscribe messages
