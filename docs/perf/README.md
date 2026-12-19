# Load test and the connection pool

Laptop numbers, not Render: the client, the API (one uvicorn process) and PostgreSQL share one computer, and Render's
network, CPU share and database are different. Use them to compare two settings, not to size production.

## Repeat it

```
cd backend && uv run python -m loadtest.run
```

It starts its own uvicorn on a free local port against the per-copy database of `tests/e2e/e2e_db.py` (dropped and
migrated before each configuration, dropped at the end) and refuses any address that is not local. Demo-card payments
only: no mono, no assistant model, no mail. It fails the run if a drone gets two overlapping flights after the 20
concurrent payments (passed in both runs below). `uv run pytest tests/test_loadtest.py` checks the address guard and the
overlap check. The pool run uses `backend/loadtest/pooled.py`, which swaps the engine of `app/db.py` for a pool of 5
(`pool_pre_ping`, no overflow) without changing `app/db.py`.

## Run of 2026-12-19, commit 3ab29d9

Computer: macOS 26.6 arm64, 10 CPUs, Python 3.13. Settings: `FLIGHT_SCALE=1`, `FLEET_SIZE=5`, 10 s per step,
PostgreSQL `max_connections = 100`. Sockets: 5 per user, each user from its own address (`X-Client-IP` with the proxy
secret), so `PER_USER` and `PER_IP` stay as in production.

**The machine was not quiet.** Other agents ran e2e suites during this run. Load average (1 min) is printed next to each
row: 3.7 to 5.5 for NullPool, 5.4 to 8.3 for the pool (the pool ran second, so it had the busier machine). Absolute
requests/s are therefore understated and noisy; the comparison between NullPool and the pool holds, and
the pool had the worse load. A clean re-measure on a quiet machine is an optional follow-up.

### NullPool (PostgreSQL max_connections = 100; per-run API log)

Load average at its start, 1 / 5 / 15 min: 3.7 / 7.8 / 6.8

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 117 | 131 | 168 | 0 | 20 | — | 3.7 |
| read, 10 users | 3914 | 391 | 25 | 31 | 0 | 10 | — | 4.2 |
| read, 50 users | 4500 | 450 | 110 | 151 | 0 | 50 | — | 5.4 |
| read, 100 users | 4260 | 426 | 237 | 299 | 63 | 99 | — | 5.5 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 142 | 148 | 0 | 50 | 11 / 24 / 24 | 5.1 |
| maps, 200 sockets | 99 of 200 sockets ticking | — | 463 | 630 | 202 | 99 | 35 / 58 / 59 | 4.7 |
| maps, 500 sockets | 99 of 500 sockets ticking | — | 1153 | 1772 | 802 | 99 | 26 / 44 / 44 | 4.4 |

Load average at its end, 1 / 5 / 15 min: 4.4 / 7.3 / 6.7

### Pool of 5 (PostgreSQL max_connections = 100; per-run API log)

Load average at its start, 1 / 5 / 15 min: 4.8 / 7.3 / 6.7

| Scenario | Requests | Requests/s | p50, ms | p95, ms | Errors | DB connections (max) | Tick lateness p50 / p95 / max, ms | Load average, 1 min |
|---|---|---|---|---|---|---|---|---|
| pay, 20 at once | 20 | 101 | 127 | 187 | 0 | 5 | — | 5.4 |
| read, 10 users | 3902 | 390 | 21 | 53 | 0 | 5 | — | 7.3 |
| read, 50 users | 4394 | 439 | 103 | 289 | 0 | 5 | — | 8.0 |
| read, 100 users | 6192 | 619 | 141 | 434 | 0 | 5 | — | 7.9 |
| maps, 50 sockets | 50 of 50 sockets ticking | — | 65 | 108 | 0 | 5 | 6 / 64 / 65 | 7.2 |
| maps, 200 sockets | 200 of 200 sockets ticking | — | 255 | 417 | 0 | 5 | 16 / 90 / 96 | 7.2 |
| maps, 500 sockets | 500 of 500 sockets ticking | — | 1023 | 1630 | 0 | 5 | 24 / 43 / 44 | 8.3 |

Load average at its end, 1 / 5 / 15 min: 8.0 / 7.8 / 7.0

First error: read, 100 users: GET /api/orders → 500 {"message":"Internal server error","field":null,"code":null}

Tick lateness is the gap between two ticks of one socket minus the 1 s period. On the map rows, "Requests" counts the
sockets that got ticks, and p50 / p95 are the times of the sockets' `POST /api/realtime/ticket` requests sent at once.

## First error and its cause

`read, 100 users` on NullPool: `GET /api/orders` answers 500. Every request opens its own connection, 100 users hold
99 connections at once, and PostgreSQL stops at `max_connections = 100`: `sorry, too many clients already`.
The same limit breaks 200 and 500 open maps on NullPool (each map request opens a connection): only 99 sockets get
ticks, the rest fail. A pool of 5 never held more than 5 connections and had no errors at any level.
Another limit: one process, one event loop, so p95 grows with the number of simultaneous users (to 434 ms at 100 users).

## Decision: keep a pool of 5

| | NullPool | Pool of 5 |
|---|---|---|
| Errors, 100 users read | 63 | 0 |
| Errors, 200 / 500 maps | 202 / 802 | 0 / 0 |
| Sockets ticking, 200 / 500 | 99 / 99 | 200 / 500 |
| DB connections, max | 99 | 5 |
| read, 100 users: requests/s, p50, p95 | 426, 237, 299 ms | 619, 141, 434 ms |
| read, 10 users: p50, p95 | 25, 31 ms | 21, 53 ms |
| pay, 20 at once: p50, p95 | 131, 168 ms | 127, 187 ms |
| tick lateness p95, 200 maps | 58 ms (of 99 sockets) | 90 ms (of 200) |

Read p95 under 50 and 100 users is not better with the pool (289 and 434 ms against 151 and 299 ms), because requests
wait for one of 5 connections; p50 and throughput are better at 100 users. The case for the pool is the errors and the
connection count, not a p95 gain, so the "clearly better p95" bar of the task is not met by itself.
Neon drops idle connections when it sleeps, hence `pool_pre_ping`. The change to `app/db.py` is **not made in this
change**: it is for the coordinator to schedule (M6 edits nearby), and it must be checked against the fleet lock
(`app/fleet.py`) and the order locks (`app/routers/orders.py`) with the backend race tests.
