import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import cleanup, errors
from app.payments import reconcile_forever
from app.routers import auth, cards, history, me, notices, password_reset, payments, promos, shops
from app.routers import orders as orders_router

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
    reconcile = asyncio.create_task(reconcile_forever())  # lost mono webhooks; off without MONO_TOKEN
    yield
    reconcile.cancel()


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
app.include_router(payments.router)


@app.get("/api/health")
async def health():
    # The host's health check: no database, no proxy secret (see errors._Boundaries).
    return {"ok": True}
