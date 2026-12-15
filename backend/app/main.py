from fastapi import FastAPI

from app import errors
from app.routers import auth

app = FastAPI(title="Dronex API")
errors.install(app)
app.include_router(auth.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
