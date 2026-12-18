async def test_health(client, monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True, "commit": None}


async def test_health_reports_the_deployed_commit(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "2520130bb9a4c0de2520130bb9a4c0de25201300")
    assert (await client.get("/api/health")).json() == {"ok": True, "commit": "2520130"}


async def test_unknown_route_has_error_shape(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404 and r.json() == {"message": "Not found", "field": None, "code": None}


async def test_non_json_body_is_415(client):
    r = await client.post("/api/health", content="x=1", headers={"content-type": "text/plain"})
    assert r.status_code == 415


async def test_validation_error_shape_camel_case(client):
    from pydantic import BaseModel, Field

    from app.main import app

    class Body(BaseModel):
        first_name: str = Field(min_length=2)

    @app.post("/api/_t_validate")
    async def _v(b: Body):
        return {}

    r = await client.post("/api/_t_validate", json={"first_name": "x"})
    assert r.status_code == 422 and r.json()["field"] == "firstName" and r.json()["message"]


async def test_api_error_shape(client):
    from app.errors import ApiError
    from app.main import app

    @app.get("/api/_t_err")
    async def _e():
        raise ApiError(409, "Taken", "email")

    r = await client.get("/api/_t_err")
    assert r.status_code == 409 and r.json() == {"message": "Taken", "field": "email", "code": None}


async def test_broken_json_has_no_numeric_field(client):
    r = await client.post("/api/auth/login", content='{"email":', headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["field"] is None
