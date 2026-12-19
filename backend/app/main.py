import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app import assistant_actions, cleanup, errors, realtime, tracing
from app.payments import reconcile_forever
from app.routers import assistant, auth, cards, cart, catalog, history, me, notices, password_reset, payments, promos, shops
from app.routers import orders as orders_router
from app.routers import realtime as realtime_router

# uvicorn configures only its own loggers; give ours (app.*) INFO and a handler, other loggers keep their levels.
_log = logging.getLogger("app")
if not _log.handlers:
    _log.setLevel(logging.INFO)
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    _log.addHandler(_h)


class HideTicket(logging.Filter):
    """uvicorn logs a WebSocket's path with its query: "/ws?ticket=…". A pass refused before use is live for 30 s."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(re.sub(r"ticket=[^&\s\"]*", "ticket=***", a) if isinstance(a, str) else a
                                for a in record.args)
        return True


for _name in ("uvicorn.error", "uvicorn.access"):
    logging.getLogger(_name).addFilter(HideTicket())


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:  # off without the Langfuse keys
        tracing.setup()
    except Exception as e:  # the API still starts, untraced. The type only, never the keys
        _log.warning("tracing not set up: %s", type(e).__name__)
    try:  # the LangGraph checkpointer's own tables (not in Alembic); about 10 ms when they exist
        await assistant_actions.setup()
    except Exception as e:  # the API still starts: an action then ends as `failed`. The type only, never the URL
        _log.warning("checkpoint tables not set up: %s", type(e).__name__)
    await cleanup.run_safely()  # schedule on the host: the Deploy milestone
    broadcast = asyncio.create_task(realtime.run())
    reconcile = asyncio.create_task(reconcile_forever())  # lost mono webhooks; off without MONO_TOKEN
    yield
    for task in (broadcast, reconcile):
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task  # finished before the engine goes
    tracing.shutdown()  # sends the queued spans: Render stops an idle free instance


app = FastAPI(title="Dronex API", lifespan=lifespan)
errors.install(app)
app.include_router(auth.router)
app.include_router(password_reset.router)
app.include_router(me.router)
app.include_router(cards.router)
app.include_router(shops.router)
app.include_router(catalog.router)
app.include_router(cart.router)
app.include_router(orders_router.router)
app.include_router(history.router)
app.include_router(notices.router)
app.include_router(promos.router)
app.include_router(payments.router)
app.include_router(realtime_router.router)
app.include_router(assistant.router)
realtime.add_schemas(app)


@app.get("/api/health")
async def health():
    # The host's health check: no database, no proxy secret (see errors._Boundaries). `commit` is the deployed
    # commit (Render sets RENDER_GIT_COMMIT), null elsewhere: prod-check compares it with main.
    return {"ok": True, "commit": os.environ.get("RENDER_GIT_COMMIT", "")[:7] or None}
