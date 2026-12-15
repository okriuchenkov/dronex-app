from fastapi import FastAPI

from app import errors
from app.routers import auth, cards, me

app = FastAPI(title="Dronex API")
errors.install(app)
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(cards.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
