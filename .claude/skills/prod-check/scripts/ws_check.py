"""WebSocket checks for the prod-check skill.

Usage: ws_check.py <cookie file>   (Netscape format, written by `curl -c` in step 6, "Try demo")
Prints one line per case and exits 1 if any case fails. Never prints tickets or cookies.
"""
import asyncio
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request

import websockets
from websockets.exceptions import InvalidStatus, WebSocketException

SITE = "https://dronex-app.vercel.app"
FOREIGN_ORIGIN = "https://evil.test"
TICK_WINDOW = 6  # seconds to listen
MIN_TICKS = 4  # the server ticks about once a second

results = []


def report(case, ok, seen):
    results.append(ok)
    print(f"{case}: {seen} {'✅' if ok else '❌'}")


def api(opener, method, path):
    req = urllib.request.Request(
        SITE + path, method=method, headers={"Origin": SITE, "User-Agent": "dronex-prod-check"}
    )
    with opener.open(req, timeout=60) as resp:
        return json.load(resp)


def new_ticket(opener):
    """Returns the bare WebSocket URL and the same URL with a fresh single-use ticket."""
    t = api(opener, "POST", "/api/realtime/ticket")
    return t["url"], f"{t['url']}?ticket={t['ticket']}"


async def handshake(url, origin):
    """HTTP status of the WebSocket handshake (101 if it opened), or the error name."""
    try:
        async with websockets.connect(url, origin=origin, open_timeout=20):
            return 101
    except InvalidStatus as e:
        return e.response.status_code
    except (OSError, TimeoutError, WebSocketException) as e:
        return type(e).__name__


async def count_ticks(url, order_id):
    ticks = 0
    async with websockets.connect(url, origin=SITE, open_timeout=20) as ws:
        await ws.send(json.dumps({"type": "subscribe", "orderId": order_id}))
        deadline = time.monotonic() + TICK_WINDOW
        while (left := deadline - time.monotonic()) > 0:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), left))
            except TimeoutError:
                break
            ticks += msg.get("type") == "tick"
    return ticks


async def main(opener):
    bare, url = new_ticket(opener)
    code = await handshake(bare, SITE)
    report("no ticket", code == 403, code)
    code = await handshake(url, FOREIGN_ORIGIN)
    report("foreign origin", code == 403, code)

    flying = [o["id"] for o in api(opener, "GET", "/api/orders") if o["status"] == "in_progress"]
    _, url = new_ticket(opener)
    if flying:
        ticks = await count_ticks(url, flying[0])
        report(f"ticks in {TICK_WINDOW}s", ticks >= MIN_TICKS, ticks)
    else:
        report("order in flight", False, "none")
        await handshake(url, SITE)  # use the ticket anyway, so the reuse case below still means something
    code = await handshake(url, SITE)
    report("reused ticket", code == 403, code)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    jar = http.cookiejar.MozillaCookieJar(sys.argv[1])
    jar.load(ignore_discard=True, ignore_expires=True)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    try:
        asyncio.run(main(opener))
    except urllib.error.HTTPError as e:
        report(e.url.removeprefix(SITE), False, f"HTTP {e.code}")
    sys.exit(0 if results and all(results) else 1)
