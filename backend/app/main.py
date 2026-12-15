from fastapi import FastAPI

from app import errors
from app.routers import auth, shops
from app.routers import orders as orders_router

app = FastAPI(title="Dronex API")
errors.install(app)
app.include_router(auth.router)
app.include_router(shops.router)
app.include_router(orders_router.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
