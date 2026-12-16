import pytest

from app.limits import ip_key
from app.settings import settings
from test_limits import wrong

FORBIDDEN = {"message": "Forbidden", "field": None, "code": None}


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", "s")


def via(ip):
    return {"x-proxy-secret": "s", "x-client-ip": ip}


async def test_no_secret_configured_keeps_m3(client):
    # No PROXY_SECRET: X-Client-IP is ignored (forged addresses differ), the limit counts the connection's address.
    for i in range(5):
        assert (await wrong(client, **{"x-client-ip": f"10.0.0.{i}", "x-proxy-secret": "s"})).status_code == 401
    assert (await wrong(client, **{"x-client-ip": "10.0.0.9"})).status_code == 429


async def test_missing_secret_403(client, secret):
    r = await wrong(client)
    assert r.status_code == 403 and r.json() == FORBIDDEN


async def test_wrong_secret_403(client, secret):
    assert (await wrong(client, **{"x-proxy-secret": "x"})).json() == FORBIDDEN
    r = await client.get("/api/auth/session", headers={"x-proxy-secret": "x"})
    assert r.status_code == 403 and r.json() == FORBIDDEN


async def test_health_open(client, secret):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


async def test_client_ip_from_proxy(client, secret):
    for _ in range(5):
        assert (await wrong(client, **via("10.0.0.1"))).status_code == 401
    assert (await wrong(client, **via("10.0.0.1"))).status_code == 429
    assert (await wrong(client, **via("10.0.0.2"))).status_code == 401


async def test_ipv6_grouped_by_64(client, secret):
    for i in range(1, 31):
        assert (await wrong(client, f"u{i}@x.io", **via(f"2001:db8::{i:x}"))).status_code == 401
    r = await wrong(client, "u31@x.io", **via("2001:db8::ffff"))
    assert r.status_code == 429
    assert (await wrong(client, "u31@x.io", **via("2001:db8:0:1::1"))).status_code == 401  # next /64: own counter


async def test_ipv6_email_ip_key_grouped_by_64(client, secret):
    # login_email_ip (5 per e-mail and IP) too: a new address in the same /64 is the same counter.
    for i in range(1, 6):
        assert (await wrong(client, **via(f"2001:db8::{i}"))).status_code == 401
    assert (await wrong(client, **via("2001:db8::ffff"))).status_code == 429


def test_ip_key():
    assert ip_key("2001:db8:1:2:3::1") == "2001:db8:1:2::/64"
    assert ip_key("::ffff:1.2.3.4") == "1.2.3.4"  # IPv4 written as IPv6: its own address, not one shared /64
    assert ip_key("1.2.3.4") == "1.2.3.4"
    assert ip_key("junk") == "junk"


async def test_403_has_api_headers(client, secret):
    r = await client.get("/api/auth/session")
    assert r.status_code == 403
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
