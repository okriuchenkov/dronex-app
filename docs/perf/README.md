# Load test and the connection pool

Laptop numbers, not Render: the client, the API (one uvicorn process) and PostgreSQL share one computer, and Render's
network, CPU share and database are different. Use them to compare settings, not to size production.

## Repeat it

```
cd backend && uv run python -m loadtest.run
```

It starts its own uvicorn on a free local port against the per-copy database of `tests/e2e/e2e_db.py` (dropped and
migrated before each configuration, dropped at the end) and refuses any address that is not local. Demo-card payments
only: no mono, no assistant model, no mail. It fails the run if a drone gets two overlapping flights after the 20
concurrent payments (passed in all three runs). `uv run pytest tests/test_loadtest.py` checks the address guard and the
overlap check. NullPool and the strict pool of 5 are built by `backend/loadtest/pooled.py` over the same app; the third
run is `app/db.py` as it is (pool of 5, overflow 10).

## Run of 2026-12-19, commit 203d756

Computer: macOS 26.6 arm64, 10 CPUs, Python 3.13. Settings: `FLIGHT_SCALE=1`, `FLEET_SIZE=5`, 10 s per step,
PostgreSQL `max_connections = 100`. Sockets: 5 per user, each user from its own address (`X-Client-IP` with the proxy
secret), so `PER_USER` and `PER_IP` stay as in production.

**The machine was not quiet.** Other agents ran e2e suites during the run; the 1-minute load average printed next to
each row was 4.4 to 7.0 for NullPool, 3.7 to 5.0 for the pool of 5 and 2.8 to 3.9 for pool 5+10 (the runs go one after
another, so the later ones had a calmer machine, which flatters them a little). Absolute requests/s are understated and
noisy; the NullPool errors do not depend on the load. A clean re-measure on a quiet machine is an optional follow-up.
An earlier run (strict pool of 5 at load 5 to 8, commit 3ab29d9) had the pool's read p95 worse than NullPool's
(289 and 434 ms against 151 and 299 ms at 50 and 100 users), so the "clearly better p95" criterion was not reliably met
for the strict pool; this run shows the opposite. The pool's p95 is within the noise of the load.

### NullPool (PostgreSQL max_connections = 100; per-run API log)

Load average at its start, 1 / 5 / 15 min: 4.4 / 5.3 / 5.1

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 106 | 144 | 183 | 0 | 17 | — | 4.4 |
| read, 10 users | 4380 | 438 | 22 | 27 | 0 | 10 | — | 5.3 |
| read, 50 users | 4600 | 460 | 105 | 151 | 0 | 50 | — | 6.8 |
| read, 100 users | 3622 | 362 | 256 | 410 | 26 | 99 | — | 7.0 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 133 | 142 | 0 | 50 | 23 / 42 / 42 | 6.2 |
| maps, 200 sockets | 99 of 200 sockets ticking | — | 567 | 674 | 202 | 99 | 33 / 48 / 49 | 5.2 |
| maps, 500 sockets | 99 of 500 sockets ticking | — | 1343 | 2034 | 802 | 99 | 35 / 56 / 57 | 4.8 |

Load average at its end, 1 / 5 / 15 min: 4.8 / 5.4 / 5.2

### Pool of 5 (PostgreSQL max_connections = 100; per-run API log)

Load average at its start, 1 / 5 / 15 min: 4.6 / 5.3 / 5.2

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 265 | 52 | 73 | 0 | 5 | — | 4.6 |
| read, 10 users | 11010 | 1101 | 9 | 17 | 0 | 5 | — | 4.6 |
| read, 50 users | 10616 | 1062 | 46 | 128 | 0 | 5 | — | 4.7 |
| read, 100 users | 10314 | 1031 | 95 | 275 | 0 | 5 | — | 5.0 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 54 | 83 | 0 | 5 | 17 / 23 / 23 | 4.3 |
| maps, 200 sockets | 200 of 200 sockets ticking | — | 197 | 326 | 0 | 5 | 28 / 38 / 40 | 3.8 |
| maps, 500 sockets | 500 of 500 sockets ticking | — | 537 | 841 | 0 | 5 | 46 / 51 / 53 | 3.7 |

Load average at its end, 1 / 5 / 15 min: 3.7 / 5.0 / 5.0

### Pool of 5 with overflow 10 (app/db.py) (PostgreSQL max_connections = 100; per-run API log)

Load average at its start, 1 / 5 / 15 min: 3.5 / 4.9 / 5.0

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 201 | 75 | 97 | 0 | 15 | — | 3.5 |
| read, 10 users | 12148 | 1215 | 8 | 9 | 0 | 12 | — | 3.9 |
| read, 50 users | 10776 | 1078 | 41 | 136 | 0 | 15 | — | 3.8 |
| read, 100 users | 10542 | 1054 | 88 | 311 | 0 | 15 | — | 3.7 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 80 | 110 | 0 | 15 | 18 / 20 / 20 | 3.6 |
| maps, 200 sockets | 200 of 200 sockets ticking | — | 204 | 332 | 0 | 15 | 30 / 38 / 39 | 3.1 |
| maps, 500 sockets | 500 of 500 sockets ticking | — | 530 | 800 | 0 | 15 | 45 / 55 / 56 | 2.8 |

Load average at its end, 1 / 5 / 15 min: 2.7 / 4.4 / 4.8

First error: read, 100 users: GET /api/orders → 500 {"message":"Internal server error","field":null,"code":null}

Tick lateness is the gap between two ticks of one socket minus the 1 s period. On the map rows, "Requests" counts the
sockets that got ticks, and p50 / p95 are the times of the sockets' `POST /api/realtime/ticket` requests sent at once.

## Before and after

| | NullPool | Pool of 5 | Pool 5 + overflow 10 |
|---|---|---|---|
| Errors, read 100 users | 26 | 0 | 0 |
| Errors, 200 / 500 maps | 202 / 802 | 0 / 0 | 0 / 0 |
| Sockets ticking, 200 / 500 | 99 / 99 | 200 / 500 | 200 / 500 |
| DB connections, max | 99 | 5 | 15 |
| read, 100 users: requests/s, p50, p95 | 362, 256, 410 ms | 1031, 95, 275 ms | 1054, 88, 311 ms |
| read, 10 users: p50, p95 | 22, 27 ms | 9, 17 ms | 8, 9 ms |
| pay, 20 at once: p50, p95 | 144, 183 ms | 52, 73 ms | 75, 97 ms |

## First error and its cause

`read, 100 users` on NullPool: `GET /api/orders` answers 500. Every request opens its own connection, 100 users hold
99 connections at once, and PostgreSQL stops at `max_connections = 100`: `sorry, too many clients already`.
The same limit breaks 200 and 500 open maps on NullPool (each map request opens a connection): only 99 sockets get
ticks, the rest fail. Pools never held more than their size and had no errors at any level.
Another limit: one process, one event loop, so p95 grows with the number of simultaneous users.
A chat turn holds its connection for the whole model reply (up to about 30 s; M6 decides whether a turn releases it
during the model call). About 15 concurrent assistant turns per process therefore exhaust the pool, and the next
request waits `pool_timeout` = 5 s and gets a 503 "The service is busy, try again". The load test does not run chats.

## Decision: pool of 5 with overflow 10 (`app/db.py`)

The plan's criterion was "keep a pool only if p95 gets clearly better". For the strict pool of 5 it was not met in the
first run (p95 worse at 50 and 100 users because requests queue for 5 connections; better in this one). The owner
chose pool 5 + overflow 10 (at most 15 connections per process) for zero errors under the connection limit, and so that
long assistant turns do not block every other request behind 5 connections. Also set: `pool_pre_ping` and
`pool_recycle=240` (Neon suspends compute after about 5 minutes idle and drops connections), `pool_timeout=5`.

Production `DATABASE_URL` is Neon's direct connection, a host without `-pooler` (`docs/deploy.md`, step 2: the
pooler's transaction mode breaks asyncpg prepared statements), so `statement_cache_size=0` is not needed. 15 connections
per process (one Render process) is well under the Neon free compute's connection limit (about 100, like the local
PostgreSQL).

Checks. A pooled asyncpg connection belongs to one event loop, and every backend test (and Starlette's `TestClient`)
has its own, so **the backend tests run on NullPool** (`DB_NULLPOOL`, set in `tests/conftest.py`): they do not exercise the
pool. `tests/test_db_pool.py` covers the pool itself (a dropped connection is replaced; an exhausted pool answers 503),
and the e2e suite runs a real uvicorn on the pool. The fleet lock and order locks are row locks in the database, so they
work the same on a pool; the race tests pass on NullPool, and the load test's 20 concurrent payments pass on all three.
