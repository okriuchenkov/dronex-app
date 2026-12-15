from fastapi import FastAPI

from app import errors

app = FastAPI(title="Dronex API")
errors.install(app)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
