import asyncio
import hashlib
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import asyncpg
import httpx
import pytest
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

from app.envfile import env_path

CHECKPOINT_TABLES = ["checkpoints", "checkpoint_blobs", "checkpoint_writes"]  # LangGraph's own, not in Base.metadata
BACKEND = Path(__file__).resolve().parent.parent
# Parallel worktrees share one Postgres but each gets its own database.
TEST_DB = f"dronex_test_{hashlib.md5(str(BACKEND.parent).encode()).hexdigest()[:8]}"
# Read .env directly: importing app.* before the override would bind settings/engine to the working DB.
_url = make_url(os.environ.get("DATABASE_URL") or dotenv_values(env_path(BACKEND))["DATABASE_URL"])
# NullPool in tests: a pooled asyncpg connection belongs to one event loop, and every test (and Starlette's TestClient
# in test_realtime) has its own. tests/test_db_pool.py checks the pool of app/db.py itself.
os.environ.setdefault("DB_NULLPOOL", "1")
os.environ["DATABASE_URL"] = _url.set(database=TEST_DB).render_as_string(hide_password=False)

from app import assistant_actions  # noqa: E402
from app import clock as clock_module  # noqa: E402
from app import mail  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.settings import settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    dsn = _url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)

    async def recreate():
        c = await asyncpg.connect(dsn)
        await c.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
        await c.execute(f'CREATE DATABASE "{TEST_DB}"')
        await c.close()

    asyncio.run(recreate())
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
    asyncio.run(assistant_actions.setup())  # the checkpoint tables: the test client runs without the lifespan


@pytest.fixture(autouse=True)
async def _clean_tables():
    assert engine.url.database == TEST_DB, f"tests must run on {TEST_DB}, got {engine.url.database}"
    yield
    tables = ", ".join([f'"{t.name}"' for t in Base.metadata.sorted_tables] + CHECKPOINT_TABLES)
    if tables:
        async with engine.begin() as conn:
            await conn.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")


class Clock:
    value = None

    def set(self, dt):
        self.value = dt

    def advance(self, seconds):
        self.value += timedelta(seconds=seconds)


@pytest.fixture(autouse=True)
def _no_proxy_secret(monkeypatch):
    """A PROXY_SECRET in backend/.env must not turn every test into a 403; tests that need one set it themselves."""
    monkeypatch.setattr(settings, "proxy_secret", "")


@pytest.fixture(autouse=True)
def _no_resend_key(monkeypatch):
    """A RESEND_API_KEY in backend/.env must not send tests to the real Resend instead of the outbox/Mailpit."""
    monkeypatch.setattr(settings, "resend_api_key", "")


@pytest.fixture(autouse=True)
def _no_real_mono(monkeypatch):
    """A MONO_TOKEN in backend/.env must never reach api.monobank.ua from tests: mono is off unless a test fakes it."""
    monkeypatch.setattr(settings, "mono_token", "")
    monkeypatch.setattr(settings, "mono_api_url", "http://mono.invalid")


@pytest.fixture(autouse=True)
def _no_real_gemini(monkeypatch):
    """A GEMINI_API_KEY in backend/.env must never reach Google from tests: the assistant runs on the scripted model."""
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "assistant_model", "test")
    monkeypatch.setattr(settings, "assistant_demo_only", True)


@pytest.fixture(autouse=True)
def _no_real_langfuse(monkeypatch):
    """Langfuse keys in the local settings must never send tests' traces anywhere: off unless a test fakes them."""
    monkeypatch.setattr(settings, "langfuse_public_key", "")
    monkeypatch.setattr(settings, "langfuse_secret_key", "")
    monkeypatch.setattr(settings, "langfuse_host", "http://langfuse.invalid")


@pytest.fixture
def clock(monkeypatch):
    c, real = Clock(), clock_module.now
    monkeypatch.setattr(clock_module, "now", lambda: c.value or real())
    return c


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def outbox(monkeypatch):
    """Letters the app tried to send; app.mail.send is replaced, nothing leaves the process."""
    sent = []
    monkeypatch.setattr(mail, "send", lambda to, subject, text: sent.append({"to": to, "subject": subject, "text": text}))
    return sent


@pytest.fixture(autouse=True)
def _no_real_mail(request):
    # Whatever backend/.env says, tests never reach an SMTP server (test_mail.py fakes smtplib itself).
    if request.module.__name__ != "test_mail":
        request.getfixturevalue("outbox")
