"""Load test of a local API: `cd backend && uv run python -m loadtest.run` (the numbers are in docs/perf/README.md).

It starts its own uvicorn on a free port against the per-copy e2e database (tests/e2e/e2e_db.py: dropped, migrated and
seeded before each configuration, dropped at the end), with NullPool, a strict pool of 5 (loadtest/pooled.py) and
app/db.py as it is, and refuses any address that is not this computer. No provider is called: payments are demo-card
payments, mono and the assistant are off.

Scenarios, per configuration:
  pay   — N users pay their orders at the same moment (the shared fleet of 5 drones); the run fails if any drone
          ends up with two flights that overlap;
  read  — N users at once, each in a closed loop (no think time): GET /api/orders, GET /api/orders/{id}/tracking;
  maps  — N open WebSockets (5 per user, each user from its own address), each subscribed to the user's order;
          lateness of a tick = the gap from the previous tick on the same socket minus the 1 s period.
"""
import argparse
import asyncio
import ipaddress
import json
import os
import platform
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

BACKEND = Path(__file__).resolve().parent.parent
E2E_DB = str(BACKEND.parent / "tests" / "e2e" / "e2e_db.py")
TICK = 1.0  # app.realtime.TICK
PER_USER = 5  # app.realtime.PER_USER: sockets one user may hold
TURNAROUND_S = 60  # app.fleet.TURNAROUND_S at FLIGHT_SCALE=1: a drone is busy this long after it arrives


def require_local(url: str) -> str:
    """The URL if its host is this computer, else stop: the load test never runs against Render, Neon or Vercel.
    The message names the host only: a database URL carries the password."""
    host = urlsplit(url).hostname or ""
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local:
        raise SystemExit(f"Refusing to run: {host or 'this address'!r} is not a local address (localhost only)")
    return url


def overlaps(flights: list[tuple[str, datetime, datetime]]) -> list[tuple]:
    """Pairs of (drone, start, end) where one drone's flight starts before its earlier one has ended."""
    bad, last = [], {}
    for f in sorted(flights):
        prev = last.get(f[0])
        if prev and f[1] < prev[2]:
            bad.append((prev, f))
        if not prev or f[2] > prev[2]:
            last[f[0]] = f
    return bad


def pct(values: list[float], p: int) -> float:
    """Nearest-rank percentile; 0 for no values."""
    s = sorted(values)
    return s[max(0, -(-len(s) * p // 100) - 1)] if s else 0.0


def ms(seconds: float) -> str:
    return f"{seconds * 1000:.0f}"


def load() -> str:
    """The computer's load average over 1 / 5 / 15 minutes: other work on it makes every number here worse."""
    return " / ".join(f"{v:.1f}" for v in os.getloadavg())


class Stats:
    first_error: tuple[str, str] | None = None  # (scenario, what) of the whole run

    def __init__(self, label: str):
        self.label, self.times, self.errors, self.late, self.db_max = label, [], 0, [], 0

    def error(self, what: str) -> None:
        self.errors += 1
        Stats.first_error = Stats.first_error or (self.label, what)

    def row(self, seconds: float | None, count: str = "") -> str:
        late = " / ".join(ms(v) for v in (pct(self.late, 50), pct(self.late, 95), max(self.late))) if self.late else "—"
        n = len(self.times)
        return (f"| {self.label} | {count or n} | {f"{n / seconds:.0f}" if seconds else "—"} | {ms(pct(self.times, 50))} "
                f"| {ms(pct(self.times, 95))} | {self.errors} | {self.db_max} | {late} | {os.getloadavg()[0]:.1f} |")


class User:
    def __init__(self, base: str, secret: str, ip: str):
        import httpx

        # Its own address (X-Client-IP is trusted with the proxy secret): the per-address limits stay as in production.
        self.http = httpx.AsyncClient(base_url=base, timeout=60, headers={"X-Proxy-Secret": secret, "X-Client-IP": ip})
        self.ip, self.order, self.card = ip, "", ""


async def call(stats: Stats | None, user: User, method: str, path: str, **kw):
    """One request; anything but a 2xx/3xx answer is an error of the scenario (without one: of the setup, the run stops)."""
    what = f"{method} /api/{path.split('/')[2]}"
    t = time.perf_counter()
    try:
        r = await user.http.request(method, path, **kw)
        err = None if r.status_code < 400 else f"{what} → {r.status_code} {r.text[:200]}"
    except Exception as e:  # timeouts, refused or reset connections
        r, err = None, f"{what} → {type(e).__name__}"
    if stats is None:
        if err:
            raise SystemExit(f"setup failed: {err}")
        return r
    stats.times.append(time.perf_counter() - t)
    if err:
        stats.error(err)
    return r


async def watch_db(dsn: str, name: str, current: list[Stats]) -> None:
    """Sample the database's open connections (other than this one) into the scenario that is running."""
    import asyncpg

    c = await asyncpg.connect(dsn)
    try:
        while True:
            n = await c.fetchval("select count(*) from pg_stat_activity where datname = $1 and pid <> pg_backend_pid()", name)
            if current:
                current[0].db_max = max(current[0].db_max, n)
            await asyncio.sleep(0.05)
    finally:
        await c.close()


async def make_user(i: int, base: str, secret: str, stocks: list[str], address: dict, sem: asyncio.Semaphore) -> User:
    u = User(base, secret, str(ipaddress.ip_address("10.0.0.1") + i))
    async with sem:  # Argon2 is slow on purpose
        await call(None, u, "POST", "/api/auth/register",
                   json={"name": "Load Test", "email": f"load{i}@example.com", "password": secrets.token_urlsafe(12)})
        u.card = (await call(None, u, "POST", "/api/cards",
                             json={"holder": "Load Test", "brand": "visa", "last4": "4242", "exp": "12/40"})).json()["id"]
        # An order is made from the cart: one pack from a shelf row, user i from row i (the rows are taken round).
        # A shelf that runs out (more users than packs on the shelves) is 409 out_of_stock: "setup failed".
        await call(None, u, "POST", "/api/cart/items", json={"stockId": stocks[i % len(stocks)], "quantity": 1})
        u.order = (await call(None, u, "POST", "/api/orders", json={"address": address})).json()["id"]
    return u


async def pay(stats: Stats | None, users: list[User]) -> float:
    t = time.perf_counter()
    await asyncio.gather(*(call(stats, u, "POST", f"/api/orders/{u.order}/pay", json={"method": "card", "cardId": u.card})
                           for u in users))
    return time.perf_counter() - t


async def check_fleet(dsn: str, paid: int) -> None:
    """Every paid order has a drone, and no drone has two flights at once (till arrival plus the turnaround)."""
    import asyncpg

    c = await asyncpg.connect(dsn)
    rows = await c.fetch(
        "select d.code, o.departs_at, o.departs_at + (o.duration_s + o.delay_s + $1) * interval '1 second'"
        " from orders o join drones d on d.id = o.drone_id join users u on u.id = o.user_id"
        " where o.payment_status = 'paid' and u.email like 'load%@example.com'", TURNAROUND_S)
    await c.close()
    bad = overlaps([tuple(r) for r in rows])
    if len(rows) != paid or bad:
        raise SystemExit(f"FAILED: {paid} payments, {len(rows)} flights with a drone, overlapping: {bad}")


async def read(stats: Stats, users: list[User], seconds: float) -> None:
    end = time.monotonic() + seconds

    async def loop(u: User) -> None:
        while time.monotonic() < end:
            await call(stats, u, "GET", "/api/orders")
            await call(stats, u, "GET", f"/api/orders/{u.order}/tracking")

    await asyncio.gather(*map(loop, users))


async def maps(stats: Stats, users: list[User], n: int, seconds: float, ws_url: str, origin: str) -> int:
    """n sockets, PER_USER per user, held for `seconds` once all are open; returns how many got ticks meanwhile."""
    import websockets

    ready, t0, ticking = [], [float("inf")], set()

    async def one(i: int) -> None:
        u = users[i // PER_USER]
        try:
            r = await call(stats, u, "POST", "/api/realtime/ticket")
            async with websockets.connect(f"{ws_url}?ticket={r.json()['ticket']}", origin=origin,
                                          additional_headers={"X-Forwarded-For": u.ip}) as ws:
                await ws.send(json.dumps({"type": "subscribe", "orderId": u.order}))
                ready.append(i)
                last = None
                async for raw in ws:
                    if json.loads(raw)["type"] != "tick":
                        continue
                    now = time.perf_counter()
                    if last and last >= t0[0]:  # both ticks came with every socket open
                        stats.late.append(max(0.0, now - last - TICK))
                        ticking.add(i)
                    last = now
            stats.error("socket closed by the server")
        except Exception as e:
            ready.append(i)
            stats.error(f"socket → {type(e).__name__}: {str(e)[:200]}")

    tasks = [asyncio.create_task(one(i)) for i in range(n)]
    while len(ready) < n:
        await asyncio.sleep(0.05)
    t0[0] = time.perf_counter()
    await asyncio.sleep(seconds)
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    return len(ticking)


def e2e_db(cmd: str, env: dict) -> str:
    return subprocess.run([sys.executable, E2E_DB, cmd], cwd=BACKEND, env=env, check=True, text=True,
                          stdout=subprocess.PIPE if cmd == "url" else subprocess.DEVNULL).stdout or ""


async def run_config(pool: str, a: argparse.Namespace, env: dict) -> None:
    import asyncpg
    import httpx

    with socket.socket() as s:
        s.bind((a.host, 0))
        port = s.getsockname()[1]
    base = require_local(f"http://{a.host}:{port}")
    env = {**env, "APP_URL": base, "ALLOWED_ORIGINS": base, "PUBLIC_WS_URL": f"ws://{a.host}:{port}/ws",
           "LOADTEST_POOL": str(pool)}
    e2e_db("setup", env)
    dsn = env["DATABASE_URL"].replace("+asyncpg", "", 1)
    name = urlsplit(dsn).path.lstrip("/")
    log = tempfile.NamedTemporaryFile(prefix=f"dronex-loadtest-pool{pool}-", suffix=".log", delete=False)
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app" if pool == "app" else "loadtest.pooled:app", "--host",
                            a.host, "--port", str(port), "--no-proxy-headers", "--log-level", "warning"],
                           cwd=BACKEND, env=env, stdout=log, stderr=log)
    current: list[Stats] = []
    watcher = None
    try:
        async with httpx.AsyncClient(base_url=base) as h:
            for _ in range(300):
                try:
                    if (await h.get("/api/health")).status_code == 200:
                        break
                except httpx.TransportError:
                    await asyncio.sleep(0.1)
            else:
                raise SystemExit(f"the API did not start, see {log.name}")
        c = await asyncpg.connect(dsn)
        limit = await c.fetchval("show max_connections")
        await c.close()
        watcher = asyncio.create_task(watch_db(dsn, name, current))
        title = {"null": "NullPool", "app": "Pool of 5 with overflow 10 (app/db.py)"}.get(pool, f"Pool of {pool}")
        print(f"\n### {title} (PostgreSQL max_connections = {limit}; API log: {log.name})\n")
        print(f"Load average at its start, 1 / 5 / 15 min: {load()}\n")
        print("| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) "
              "| Tick lateness p50 / p95 / max, ms | Load average, 1 min |")
        print("|---|---|---|---|---|---|---|---|---|", flush=True)

        secret = env["PROXY_SECRET"]
        probe = User(base, secret, "10.9.9.9")
        await call(None, probe, "POST", "/api/auth/register",
                   json={"name": "Probe", "email": "probe@example.com", "password": secrets.token_urlsafe(12)})
        stocks = [o["stockId"] for p in (await call(None, probe, "GET", "/api/products")).json()
                  for v in (await call(None, probe, "GET", f"/api/products/{p['id']}")).json()["variants"]
                  for o in v["offers"] if o["available"] >= 1]
        address = (await call(None, probe, "GET", "/api/addresses/suggest")).json()[0]
        await probe.http.aclose()
        n_users = max(a.users + [-(-m // PER_USER) for m in a.maps] + [a.payments])
        sem = asyncio.Semaphore(8)
        users = await asyncio.gather(*(make_user(i, base, secret, stocks, address, sem) for i in range(n_users)))

        st = Stats(f"pay, {a.payments} at once")
        current[:] = [st]
        took = await pay(st, users[:a.payments])
        current.clear()
        await check_fleet(dsn, a.payments - st.errors)
        print(st.row(took), flush=True)
        for i in range(a.payments, n_users, a.payments):  # the rest pay too (not measured): their orders tick on the maps
            await pay(None, users[i:i + a.payments])
        await check_fleet(dsn, n_users - st.errors)

        for n in a.users:
            st = Stats(f"read, {n} users")
            current[:] = [st]
            await read(st, users[:n], a.seconds)
            current.clear()
            print(st.row(a.seconds), flush=True)
        for n in a.maps:
            st = Stats(f"maps, {n} sockets")  # p50 and p95: its n ticket requests, sent all at once
            current[:] = [st]
            ticking = await maps(st, users, n, a.seconds, env["PUBLIC_WS_URL"], base)
            current.clear()
            if ticking < n - st.errors:
                st.error(f"{n - st.errors - ticking} sockets got no ticks")
            print(st.row(None, f"{ticking} of {n} sockets ticking"), flush=True)
            await asyncio.sleep(1.5)  # the API drops the closed sockets
        await asyncio.gather(*(u.http.aclose() for u in users))
        print(f"\nLoad average at its end, 1 / 5 / 15 min: {load()}")
    finally:
        if watcher:
            watcher.cancel()
        api.terminate()
        api.wait()


def levels(s: str) -> list[int]:
    return [int(x) for x in s.split(",") if x]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--host", default="127.0.0.1", help="where the load-test API listens: a local address only")
    p.add_argument("--pools", type=lambda s: s.split(","), default=["null", "5", "app"],
                   help="connections to compare: null = NullPool, N = a pool of N, app = what app/db.py has")
    p.add_argument("--users", type=levels, default=[10, 50, 100], help="concurrent users of the read scenario")
    p.add_argument("--maps", type=levels, default=[50, 200, 500], help="open live maps (WebSockets)")
    p.add_argument("--payments", type=int, default=20, help="payments at once")
    p.add_argument("--seconds", type=float, default=10, help="length of each read and maps step")
    a = p.parse_args()
    require_local(f"http://{a.host}")
    # Test-only values over whatever the backend's env file has: no mail, no mono, no Google; production limits and
    # flight times.
    env = {**os.environ, "FLIGHT_SCALE": "1", "FLEET_SIZE": "5", "RATE_LIMIT_IP_FACTOR": "1",
           "DEMO_PASSWORD": secrets.token_urlsafe(12), "PROXY_SECRET": secrets.token_urlsafe(24),
           "SESSION_COOKIE_SECURE": "false", "SMTP_HOST": "localhost", "SMTP_PORT": "1025", "SMTP_USER": "",
           "SMTP_PASSWORD": "", "SMTP_STARTTLS": "false", "RESEND_API_KEY": "", "MONO_TOKEN": "",
           "MONO_API_URL": "http://127.0.0.1:9", "ASSISTANT_MODEL": "test", "GEMINI_API_KEY": ""}
    env["DATABASE_URL"] = require_local(e2e_db("url", env).strip())
    git = lambda *args: subprocess.run(["git", *args], cwd=BACKEND, text=True, capture_output=True).stdout.strip()  # noqa: E731
    print(f"Date: {date.today()}. Commit: {git('rev-parse', '--short', 'HEAD')}"
          f"{' with local changes' if git('status', '--porcelain') else ''}.")
    print(f"Computer: {platform.platform()}, {os.cpu_count()} CPUs, Python {platform.python_version()}.")
    print(f"Settings: one uvicorn process on {a.host}, FLIGHT_SCALE=1, FLEET_SIZE=5, {a.seconds:g} s per step; "
          "the client, the API and PostgreSQL share the computer "
          f"({os.cpu_count()} CPUs: a 1-minute load average well under that is a quiet computer).")
    try:
        for pool in a.pools:
            asyncio.run(run_config(pool, a, env))
    finally:
        e2e_db("drop", env)
    scenario, what = Stats.first_error or ("—", "none")
    print(f"\nFirst error: {scenario}: {what}")


if __name__ == "__main__":
    main()
