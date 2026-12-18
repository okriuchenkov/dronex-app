"""app.main on a connection pool of LOADTEST_POOL connections instead of NullPool: only for the load test's comparison
(`python -m loadtest.run`, docs/perf/README.md). app/db.py itself is not changed."""
import os

from sqlalchemy.ext.asyncio import create_async_engine

from app import db

# Before app.main: every module holds the same session_factory object, so re-binding it moves them all to the pool.
# pool_pre_ping: Neon drops idle connections when it goes to sleep.
db.engine = create_async_engine(db.engine.url, pool_size=int(os.environ["LOADTEST_POOL"]), max_overflow=0,
                                pool_pre_ping=True, hide_parameters=True)
db.session_factory.configure(bind=db.engine)

from app.main import app  # noqa: E402,F401
