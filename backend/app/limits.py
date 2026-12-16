"""Attempt limits against guessing: sliding windows over the `attempts` table; keys are stored only as sha256."""
import hashlib
import ipaddress
import math
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Request
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.errors import ApiError
from app.models import Attempt
from app.settings import settings


@dataclass(frozen=True)
class Rule:
    kind: str
    limit: int
    window: timedelta
    per_ip: bool = False  # scaled by settings.rate_limit_ip_factor


def client_ip(request: Request) -> str:
    # Through the Next proxy (secret checked in errors._Boundaries): the visitor's IP that the proxy put in X-Client-IP.
    # Otherwise the connection's address: uvicorn runs with --no-proxy-headers and X-Forwarded-For is never read.
    # The result is only ever a limit key: IPv6 comes as its /64 (see ip_key), for every rule that has the IP in its key.
    if getattr(request.state, "via_proxy", False) and request.headers.get("x-client-ip"):
        return ip_key(request.headers["x-client-ip"])
    return ip_key(request.client.host) if request.client else ""


def ip_key(ip: str) -> str:
    """IPv6 → its /64 network (one host usually owns a whole /64: otherwise it gets a fresh counter with every address),
    IPv4 and anything else (also an already made "<net>/64") as is."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if a.version == 4:
        return ip
    if a.ipv4_mapped:
        return str(a.ipv4_mapped)
    return str(ipaddress.IPv6Network((int(a), 64), strict=False))


async def hit(db: AsyncSession, rules: list[tuple[Rule, str]]) -> list[int]:
    """Check every (rule, key); if all fit, record one attempt per rule, commit, return their ids.
    Over a limit: ApiError(429) with Retry-After, code = the kind of the rule with the longest wait; nothing recorded."""
    now = clock.now()
    keyed = [(rule, hashlib.sha256(f"{rule.kind}|{key}".encode()).hexdigest()) for rule, key in rules]
    # Check and record under a lock per key (held till commit), so concurrent requests cannot all pass the check.
    # Sorted: two requests never wait on each other's locks in opposite order.
    for h in sorted({h for _, h in keyed}):
        await db.execute(text("select pg_advisory_xact_lock(:k)"), {"k": int(h[:15], 16)})
    wait, code = 0, None
    for rule, h in keyed:
        limit = max(1, int(rule.limit * (settings.rate_limit_ip_factor if rule.per_ip else 1)))
        # The limit-th newest attempt in the window: while it is there the limit is reached.
        nth = await db.scalar(select(Attempt.created_at).where(
            Attempt.kind == rule.kind, Attempt.key_hash == h, Attempt.created_at > now - rule.window)
            .order_by(Attempt.created_at.desc()).offset(limit - 1).limit(1))
        if nth and (w := math.ceil((nth + rule.window - now).total_seconds())) > wait:
            wait, code = w, rule.kind
    if wait:
        minutes = math.ceil(wait / 60)
        raise ApiError(429, f"Too many attempts. Try again in {minutes} minute{'s' * (minutes != 1)}.",
                       headers={"Retry-After": str(wait)}, code=code)
    rows = [Attempt(kind=rule.kind, key_hash=h, created_at=now) for rule, h in keyed]
    db.add_all(rows)
    await db.commit()  # the attempts count from now on, even if the request fails later
    return [r.id for r in rows]


async def forgive(db: AsyncSession, ids: list[int]) -> None:
    """The attempt succeeded: it does not count."""
    await db.execute(delete(Attempt).where(Attempt.id.in_(ids)))
    await db.commit()
