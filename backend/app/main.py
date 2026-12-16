import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import cleanup, errors, realtime
from app.routers import auth, cards, history, me, notices, password_reset, promos, shops
from app.routers import orders as orders_router
from app.routers import realtime as realtime_router

# uvicorn configures only its own loggers; give ours (app.*) INFO and a handler, other loggers keep their levels.
_log = logging.getLogger("app")
if not _log.handlers:
    _log.setLevel(logging.INFO)
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    _log.addHandler(_h)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await cleanup.run_safely()  # schedule on the host: the Deploy milestone
    broadcast = asyncio.create_task(realtime.run())
    yield
    broadcast.cancel()


app = FastAPI(title="Dronex API", lifespan=lifespan)
errors.install(app)
app.include_router(auth.router)
app.include_router(password_reset.router)
app.include_router(me.router)
app.include_router(cards.router)
app.include_router(shops.router)
app.include_router(orders_router.router)
app.include_router(history.router)
app.include_router(notices.router)
app.include_router(promos.router)
app.include_router(realtime_router.router)
realtime.add_schemas(app)


@app.get("/api/health")
async def health():
    # The host's health check: no database, no proxy secret (see errors._Boundaries).
    return {"ok": True}
