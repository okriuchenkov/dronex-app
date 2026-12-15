"""The e2e database dronex_e2e_<h> (h = md5 of the checkout path, as backend/tests/conftest.py).

Run from backend/ (`uv run --directory backend python ../tests/e2e/e2e_db.py url|setup`):
  url   — print its DATABASE_URL for the API process (base URL from the backend settings, only the name swapped);
  setup — drop and create it, `alembic upgrade head`, seed the demo (DEMO_PASSWORD from the environment).
"""
import asyncio
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import asyncpg
from sqlalchemy.engine import make_url

BACKEND = Path.cwd().resolve()
sys.path.insert(0, str(BACKEND))
from app.settings import settings  # noqa: E402  (reads backend/.env via app/envfile.py, or DATABASE_URL)

NAME = f"dronex_e2e_{hashlib.md5(str(BACKEND.parent).encode()).hexdigest()[:8]}"
base = make_url(settings.database_url)
url = base.set(database=NAME).render_as_string(hide_password=False)


async def recreate() -> None:
    c = await asyncpg.connect(base.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False))
    await c.execute(f'DROP DATABASE IF EXISTS "{NAME}" WITH (FORCE)')
    await c.execute(f'CREATE DATABASE "{NAME}"')
    await c.close()


if sys.argv[1:] == ["url"]:
    print(url)
elif sys.argv[1:] == ["setup"]:
    asyncio.run(recreate())
    env = {**os.environ, "DATABASE_URL": url}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
    subprocess.run([sys.executable, "-m", "app.seed"], cwd=BACKEND, env=env, check=True)
else:
    sys.exit(__doc__)
