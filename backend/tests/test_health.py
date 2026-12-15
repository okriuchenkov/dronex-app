async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_unknown_route_has_error_shape(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404 and r.json() == {"message": "Not found", "field": None}


async def test_non_json_body_is_415(client):
    r = await client.post("/api/health", content="x=1", headers={"content-type": "text/plain"})
    assert r.status_code == 415
