"""app.main on another connection setup than app/db.py's (a pool of 5 with overflow 10): LOADTEST_POOL is `null` for
NullPool or N for a strict pool of N. Only for the load test's comparison (`python -m loadtest.run`, docs/perf/README.md)."""
import os

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app import db

# Before app.main: every module holds the same session_factory object, so re-binding it moves them all.
n = os.environ["LOADTEST_POOL"]
opts = {"poolclass": NullPool} if n == "null" else {"pool_size": int(n), "max_overflow": 0, "pool_pre_ping": True}
db.engine = create_async_engine(db.engine.url, hide_parameters=True, **opts)
db.session_factory.configure(bind=db.engine)

from app.main import app  # noqa: E402,F401
