from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import cleanup, errors
from app.routers import auth, cards, history, me, notices, password_reset, promos, shops
from app.routers import orders as orders_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    await cleanup.run_safely()  # schedule on the host: the Deploy milestone
    yield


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


@app.get("/api/health")
async def health():
    return {"status": "ok"}
