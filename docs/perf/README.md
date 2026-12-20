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

## Run of 2026-12-20, commit ee32f4d

Computer: macOS 26.6.2 arm64, 10 CPUs, Python 3.13. Settings as in the run of 2026-12-19: `FLIGHT_SCALE=1`,
`FLEET_SIZE=5`, 10 s per step, PostgreSQL `max_connections = 100`, 5 sockets per user from its own address. This is the
final `main` of M7 (M6b included). The 1-minute load average was 3.6 when the run began (the rule was to start below 4).

**Not comparable with the 2026-12-19 run for "pay".** Since #277 (M6b) every payment re-arms the hold on the order's
goods and locks the shelf rows, and the setup of each user adds a cart item before it checks out. The "pay, 20 at once"
rows therefore measure more work than before; do not read them as a regression or a gain of the pool. The read and map
rows run the same requests as before.

**The machine was not quiet again.** Other work ran on the computer: the load average climbed to 6.6 to 6.8 during the
third configuration (pool 5 + overflow 10, the one `app/db.py` uses), the table's last column shows it row by row. That
configuration's requests/s and p95 are understated and worse than the pool of 5 before it, which ran at 3.0 to 3.5; the
difference between the two pools is the noise of the load, not a finding. What does not depend on the load: NullPool
fails at 100 users and 200 / 500 sockets (connection limit), the pools do not, and the 20 concurrent payments gave no
overlapping flights on any configuration (the run fails otherwise).

### NullPool (PostgreSQL max_connections = 100)

Load average at its start, 1 / 5 / 15 min: 3.7 / 3.6 / 3.7

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 33 | 564 | 600 | 0 | 20 | — | 4.1 |
| read, 10 users | 3906 | 391 | 24 | 31 | 0 | 10 | — | 3.8 |
| read, 50 users | 2680 | 268 | 149 | 474 | 0 | 49 | — | 3.6 |
| read, 100 users | 3254 | 325 | 306 | 452 | 39 | 99 | — | 5.2 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 130 | 135 | 0 | 50 | 30 / 47 / 47 | 4.8 |
| maps, 200 sockets | 99 of 200 sockets ticking | — | 599 | 727 | 202 | 99 | 43 / 64 / 64 | 4.2 |
| maps, 500 sockets | 99 of 500 sockets ticking | — | 1438 | 2006 | 802 | 99 | 36 / 177 / 178 | 3.7 |

Load average at its end, 1 / 5 / 15 min: 3.7 / 3.7 / 3.7

### Pool of 5 (PostgreSQL max_connections = 100)

Load average at its start, 1 / 5 / 15 min: 3.4 / 3.6 / 3.7

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 213 | 60 | 92 | 0 | 5 | — | 3.4 |
| read, 10 users | 9210 | 921 | 10 | 21 | 0 | 5 | — | 3.4 |
| read, 50 users | 8392 | 839 | 55 | 160 | 0 | 5 | — | 3.4 |
| read, 100 users | 7518 | 752 | 119 | 389 | 0 | 5 | — | 3.5 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 62 | 97 | 0 | 5 | 18 / 30 / 30 | 3.2 |
| maps, 200 sockets | 200 of 200 sockets ticking | — | 204 | 360 | 0 | 5 | 30 / 45 / 46 | 3.4 |
| maps, 500 sockets | 500 of 500 sockets ticking | — | 584 | 906 | 0 | 5 | 47 / 213 / 215 | 3.0 |

Load average at its end, 1 / 5 / 15 min: 3.2 / 3.5 / 3.7

### Pool of 5 with overflow 10 (app/db.py) (PostgreSQL max_connections = 100)

Load average at its start, 1 / 5 / 15 min: 3.2 / 3.5 / 3.7

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 71 | 230 | 269 | 0 | 15 | — | 3.8 |
| read, 10 users | 4396 | 440 | 19 | 44 | 0 | 13 | — | 4.8 |
| read, 50 users | 3196 | 320 | 92 | 539 | 0 | 15 | — | 6.6 |
| read, 100 users | 4190 | 419 | 161 | 800 | 0 | 15 | — | 6.8 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 95 | 138 | 0 | 15 | 19 / 32 / 33 | 6.2 |
| maps, 200 sockets | 200 of 200 sockets ticking | — | 238 | 401 | 0 | 15 | 20 / 122 / 122 | 5.6 |
| maps, 500 sockets | 500 of 500 sockets ticking | — | 718 | 1126 | 0 | 15 | 40 / 139 / 141 | 4.8 |

Load average at its end, 1 / 5 / 15 min: 4.8 / 4.1 / 3.9

First error: read, 100 users: GET /api/orders → 500 {"message":"Internal server error","field":null,"code":null}

Compared with the run of 2026-12-19, NullPool still fails in the same places (errors at 100 users: 39 against 26; only 99
sockets of 200 and 500 tick). Both pools have zero errors at every level and tick every socket. The decision in this
document (pool 5 + overflow 10) stands.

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

## Before and after (run of 2026-12-19)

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
