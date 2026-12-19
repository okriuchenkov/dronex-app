"""Langfuse tracing (M7.3): off without both keys, only demo accounts, nothing personal on the wire, never slows the
chat. Langfuse is a local HTTP server that records what it gets (or a socket that never answers): no real calls."""
import base64
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app import assistant_fake, tracing
from app.db import session_factory
from app.main import app
from app.models import Card, Payment, User
from app.settings import settings
from test_assistant_api import chat, events, model
from test_auth import register
from test_demo import catalog, demo  # noqa: F401 (catalog: autouse fixture)
from test_assistant_actions import propose
from test_fleet import demo_with_waiting_order

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PK, SK = "pk-lf-test-public", "sk-lf-test-secret"  # fake keys: no real Langfuse is ever called


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0)


@pytest.fixture
def langfuse():
    """A fake Langfuse: records every request (path, headers, body) and answers 200."""
    got = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.got = got
    server.url = f"http://127.0.0.1:{server.server_address[1]}"
    yield server
    server.shutdown()


def keys(monkeypatch, host):
    monkeypatch.setattr(settings, "langfuse_public_key", PK)
    monkeypatch.setattr(settings, "langfuse_secret_key", SK)
    monkeypatch.setattr(settings, "langfuse_host", host)


@pytest.fixture
def traced(monkeypatch, langfuse):
    keys(monkeypatch, langfuse.url)
    tracing.setup()
    yield langfuse
    tracing.shutdown()


def flush():
    tracing._provider.force_flush()


def spans(got) -> list[tuple[str, dict]]:
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
    out = []
    for _, _, body in got:
        for rs in ExportTraceServiceRequest.FromString(body).resource_spans:
            for ss in rs.scope_spans:
                for s in ss.spans:
                    attrs = {a.key: getattr(a.value, a.value.WhichOneof("value")) for a in s.attributes}
                    out.append((s.name, attrs | {"_ms": (s.end_time_unix_nano - s.start_time_unix_nano) / 1e6}))
    return out


def test_user_hash():
    import uuid
    uid = uuid.uuid4()
    h = tracing.user_hash(uid)
    assert h == tracing.user_hash(uid) and h != tracing.user_hash(uuid.uuid4())
    assert str(uid) not in h and uid.hex not in h and len(h) == 16


# Without keys: nothing set up, nothing imported, nothing sent. A fresh interpreter, since other tests import the
# exporter into this one.
OFF = """
import asyncio, json, os, sys
calls = []
# (event, host, port) of every outgoing connection and name lookup made from Python
sys.addaudithook(lambda e, a: calls.append([e, *(list(a[1][:2]) if e == "socket.connect" else [str(a[0]), a[1]])])
                 if e in ("socket.connect", "socket.getaddrinfo") else None)
import httpx
from app import assistant_fake
from app.main import app
assistant_fake.PAUSE_S = 0

async def main():
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                     cookies={"dronex_session": os.environ["COOKIE"]}) as c:
            r = await c.post("/api/assistant/chat", json={"message": "Where is my parcel?"})
            assert r.status_code == 200 and "event: done" in r.text, r.text

asyncio.run(main())
mods = [m for m in sys.modules if m.startswith(("langfuse", "opentelemetry.exporter", "opentelemetry.proto",
                                                "google.protobuf"))]
print(json.dumps({"modules": mods, "calls": calls}))
"""


@pytest.mark.parametrize("pk,sk", [("", ""), (PK, ""), ("", SK)])
async def test_off_without_both_keys(client, pk, sk):
    await demo(client)
    env = os.environ | {"COOKIE": client.cookies["dronex_session"], "LANGFUSE_PUBLIC_KEY": pk,
                        "LANGFUSE_SECRET_KEY": sk, "LANGFUSE_HOST": "http://langfuse.invalid",
                        "ASSISTANT_MODEL": "test", "GEMINI_API_KEY": "", "PROXY_SECRET": "", "MONO_TOKEN": "",
                        "RESEND_API_KEY": "", "ASSISTANT_DEMO_ONLY": "true"}
    r = subprocess.run([sys.executable, "-c", OFF], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["modules"] == []
    port = make_url(settings.database_url).port or 5432
    assert [c for c in out["calls"] if c[0] == "socket.connect"], "the database shows up: the audit hook works"
    assert [c for c in out["calls"] if int(c[2]) != port] == []  # nothing but the database


async def test_registered_user_is_never_traced_demo_user_is(client, traced, monkeypatch):
    monkeypatch.setattr(settings, "assistant_demo_only", False)
    assert (await register(client)).status_code == 201
    assert (await chat(client)).status_code == 200
    flush()
    assert traced.got == []  # the model run had no demo turn above it: dropped

    me = await demo(client)
    ev = events((await chat(client)).text)
    assert ev[-1][0] == "done"
    flush()
    path, headers, body = traced.got[0]
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
    (rs, *_) = ExportTraceServiceRequest.FromString(body).resource_spans
    assert {a.key: a.value.string_value for a in rs.resource.attributes}["service.name"] == "dronex-api"
    assert path == "/api/public/otel/v1/traces"
    assert headers["authorization"] == "Basic " + base64.b64encode(f"{PK}:{SK}".encode()).decode()
    got = spans(traced.got)
    (turn,) = [a for n, a in got if n == "chat turn"]
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == me["email"]))
    assert turn["user.id"] == tracing.user_hash(uid)
    assert turn["model"] == "test" and turn["intent"] in ("where", "delay")
    assert turn["langfuse.trace.input"] == "Where is my parcel?"  # what `chat` asks by default
    assert turn["langfuse.trace.output"] == ev[-1][1]["text"]
    assert {a.key: a.value.string_value for a in rs.resource.attributes}["deployment.environment"] == "development"
    names = [n for n, _ in got]
    assert any("list_orders" in n for n in names) and any(n.startswith("chat") and n != "chat turn" for n in names)


async def test_registered_users_confirmed_card_is_never_traced(client, traced, monkeypatch):
    monkeypatch.setattr(settings, "assistant_demo_only", False)
    assert (await register(client)).status_code == 201
    async with session_factory() as s:
        uid = await s.scalar(select(User.id).where(User.email == "julia@gmail.com"))
    import uuid
    action = await propose("cancel", {"orders": [str(uuid.uuid4())]}, uid)
    r = await client.post(f"/api/assistant/actions/{action}", json={"confirm": True})
    assert r.json()["status"] == "done", r.text  # claimed and run (the order is unknown: its line is refused)
    flush()
    assert traced.got == []


def test_a_remote_parent_never_turns_tracing_on(traced):
    from opentelemetry import trace
    from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags
    tracer = tracing._provider.get_tracer("test")
    remote = trace.set_span_in_context(NonRecordingSpan(SpanContext(
        trace_id=1, span_id=1, is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))))
    assert not tracer.start_span("chat turn", context=remote, attributes={"user.id": "h"}).is_recording()
    assert tracer.start_span("chat turn", attributes={"user.id": "h"}).is_recording()  # a local root with a user


async def test_error_code_on_the_trace(client, traced):
    await demo(client)

    async def broken(messages, info):
        raise RuntimeError("boom")
        yield  # noqa: unreachable

    with model(broken):
        assert events((await chat(client)).text)[-1][0] == "error"
    flush()
    (turn,) = [a for n, a in spans(traced.got) if n == "chat turn"]
    assert turn["error.code"] == "assistant_failed"


async def test_no_personal_or_card_data_and_the_confirmed_action(client, clock, traced):
    o, _ = await demo_with_waiting_order(client, clock)
    cookie = client.cookies["dronex_session"]

    async def stream(messages, info):  # reads the payments (paid by card), then proposes cancelling the order
        returns = {p.tool_name: p.content for p in messages[-1].parts if isinstance(p, ToolReturnPart)}
        if "propose_cancel" in returns:
            async for chunk in assistant_fake.reply_chunks({"answer": "Press the button.", "intent": "cancel"}):
                yield chunk
        else:
            yield {0: DeltaToolCall("get_order_payments", json.dumps({"order": o}), tool_call_id="g"),
                   1: DeltaToolCall("propose_cancel", json.dumps({"orders": [o]}), tool_call_id="p")}

    with model(stream):
        ev = events((await chat(client, "cancel it")).text)
    (card,) = [d for e, d in ev if e == "confirm"]
    clock.advance(1)
    r = await client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": True})
    assert r.json()["status"] == "done", r.text
    flush()

    got = spans(traced.got)
    (action,) = [a for n, a in got if n == "assistant action"]
    assert action["kind"] == "cancel" and action["status"] == "done" and action["_ms"] > 0
    assert any("get_order_payments" in n for n, _ in got)

    email = (await client.get("/api/auth/session")).json()["email"]
    async with session_factory() as s:
        user = (await s.scalars(select(User).where(User.email == email))).one()
        cards = (await s.scalars(select(Card).where(Card.user_id == user.id))).all()
        last4s = [p for p in await s.scalars(select(Payment.card_last4).where(Payment.user_id == user.id)) if p]
    wire = b"".join(body for _, _, body in traced.got).decode("utf-8", "replace")
    assert action["user.id"] == tracing.user_hash(user.id)
    secrets = [user.email, cookie, PK, SK, str(user.id), user.id.hex]
    for c in cards:
        secrets += [str(c.id), c.holder, f'"{c.last4}"', c.exp]
    secrets += [f'"{x}"' for x in last4s]
    assert not [x for x in secrets if x in wire]
    assert not [k for k in ("last4", "holder", "brand", "card_last4", "cardId", "email") if f'"{k}"' in wire]


async def test_a_langfuse_that_never_answers_does_not_slow_the_chat(client, monkeypatch, caplog):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0.02)
    monkeypatch.setenv("OTEL_BSP_SCHEDULE_DELAY", "0")  # every span is sent at once, during the turn
    monkeypatch.setattr(tracing, "TIMEOUT_S", 1.0)
    monkeypatch.setattr(tracing, "SHUTDOWN_S", 1.5)
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen(16)  # connections wait in the backlog: accepted by nobody, never answered
    await demo(client)

    async def timed():
        t = time.monotonic()
        assert events((await chat(client)).text)[-1][0] == "done"
        return time.monotonic() - t

    await timed()  # warm-up: the agent and the model are built on first use
    plain = await timed()
    keys(monkeypatch, f"http://127.0.0.1:{silent.getsockname()[1]}")
    tracing.setup()
    try:
        with_tracing = await timed()
    finally:
        t = time.monotonic()
        with caplog.at_level(logging.WARNING):
            tracing.shutdown()  # the queued spans: one more try, bounded by SHUTDOWN_S
        stopping = time.monotonic() - t
        silent.close()
    assert stopping < tracing.SHUTDOWN_S + 0.5, stopping
    assert with_tracing < plain * 1.5 + 0.5, (plain, with_tracing)  # sent inline, each span would add TIMEOUT_S
    failed = [r for r in caplog.records if r.name == "app.tracing"]
    assert len(failed) == 1, caplog.text
    assert PK not in caplog.text and SK not in caplog.text


async def test_lifespan_sets_up_and_flushes_on_shutdown(client, monkeypatch, langfuse):
    keys(monkeypatch, langfuse.url)
    await demo(client)
    async with app.router.lifespan_context(app):
        assert tracing._provider is not None
        assert events((await chat(client)).text)[-1][0] == "done"
        assert langfuse.got == []  # batched: sent within 5 s, or at shutdown
    assert tracing._provider is None
    assert [n for n, _ in spans(langfuse.got) if n == "chat turn"]


def test_environment_is_production_on_render(monkeypatch, langfuse):
    monkeypatch.setenv("RENDER", "true")
    keys(monkeypatch, langfuse.url)
    tracing.setup()
    try:
        assert tracing._provider.resource.attributes["deployment.environment"] == "production"
    finally:
        tracing.shutdown()
