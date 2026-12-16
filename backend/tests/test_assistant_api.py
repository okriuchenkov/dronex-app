import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import delete, func, select

from app import assistant, assistant_fake
from app.db import session_factory
from app.models import AssistantMessage, Attempt, User
from app.settings import settings
from test_auth import register
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: autouse fixture)

HELLO = "Hello from the test model."
T0 = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0)


def events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        out.append((fields["event"], json.loads(fields["data"])))
    return out


async def chat(client, message="Where is my parcel?"):
    return await client.post("/api/assistant/chat", json={"message": message, "timeZone": "Europe/Kyiv"})


async def rows(user_email=None):
    async with session_factory() as s:
        q = select(AssistantMessage).order_by(AssistantMessage.created_at)
        if user_email:
            q = q.join(User).where(User.email == user_email)
        return (await s.scalars(q)).all()


def model(stream):
    return assistant.agent().override(model=FunctionModel(stream_function=stream))


async def test_chat_streams_and_stores(client, monkeypatch):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0.01)
    me = await demo(client)
    r = await chat(client)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["x-accel-buffering"] == "no"
    ev = events(r.text)
    deltas = [d["text"] for e, d in ev if e == "delta"]
    assert len(deltas) >= 3 and "".join(deltas) == HELLO
    assert ev[-1] == ("done", {}) and {e for e, _ in ev} == {"delta", "done"}

    listed = (await client.get("/api/assistant/messages")).json()
    assert [(m["role"], m["text"], m["button"]) for m in listed] == [
        ("user", "Where is my parcel?", None), ("assistant", HELLO, None)]
    assert set(listed[0]) == {"id", "role", "text", "button", "createdAt"}
    stored = (await rows(me["email"]))[1]
    assert stored.intent == "other" and stored.model == "test" and stored.error is None
    assert stored.tools == [] and stored.usage["requests"] == 1 and stored.messages


async def test_non_demo_user_403(client, monkeypatch):
    await register(client)
    r = await chat(client)
    assert r.status_code == 403 and r.json()["code"] == "assistant_demo_only"
    assert r.json()["message"] == "The assistant is available in the demo"
    assert (await client.get("/api/assistant/messages")).json()["code"] == "assistant_demo_only"
    monkeypatch.setattr(settings, "assistant_demo_only", False)
    assert (await chat(client)).status_code == 200


async def test_requires_session(client):
    assert (await chat(client)).status_code == 401
    assert (await client.get("/api/assistant/messages")).status_code == 401
    assert (await client.post("/api/assistant/clear")).status_code == 401


async def test_no_key_503(client, monkeypatch):
    await demo(client)
    monkeypatch.setattr(settings, "assistant_model", "google:gemini-3.5-flash-lite")
    r = await chat(client)
    assert r.status_code == 503 and r.json()["code"] == "assistant_unavailable"


async def test_message_bounds(client):
    await demo(client)
    for bad in ("   ", "x" * 501, " " + "x" * 501):
        r = await chat(client, bad)
        assert r.status_code == 422 and r.json()["field"] == "message", bad
    assert (await chat(client, " " + "x" * 500 + "\n")).status_code == 200
    assert (await rows())[0].text == "x" * 500  # stored stripped


async def test_busy_409(client):
    await demo(client)
    started, gate = asyncio.Event(), asyncio.Event()

    async def slow(messages, info):
        started.set()
        await gate.wait()
        async for chunk in assistant_fake.reply_chunks(info, {"answer": HELLO, "intent": "other"}):
            yield chunk

    with model(slow):
        first = asyncio.create_task(chat(client, "first"))
        await asyncio.wait_for(started.wait(), 5)
        r = await chat(client, "second")
        assert r.status_code == 409 and r.json()["code"] == "assistant_busy"
        gate.set()
        assert (await first).status_code == 200
    assert [(m.role, m.text) for m in await rows()] == [("user", "first"), ("assistant", HELLO)]
    assert (await chat(client, "third")).status_code == 200  # free again


async def test_user_limit(client, clock):
    clock.set(T0)
    await demo(client)
    for _ in range(20):
        assert (await chat(client)).status_code == 200
    r = await chat(client)
    assert r.status_code == 429 and r.json()["code"] == "assistant_user_limit"
    assert r.json()["message"] == "You've used today's messages" and int(r.headers["retry-after"]) > 0
    clock.advance(24 * 3600 + 1)
    assert (await chat(client)).status_code == 200


async def test_ip_limit(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_ip_factor", 1)
    clients = [from_ip("10.9.9.9") for _ in range(4)]
    try:
        for c in clients:
            await demo(c)
        for i in range(60):
            assert (await chat(clients[i // 20])).status_code == 200, i
        r = await chat(clients[3])
        assert r.status_code == 429 and r.json()["code"] == "assistant_ip_limit"
        async with from_ip("10.9.9.10") as other:
            await demo(other)
            assert (await chat(other)).status_code == 200
    finally:
        for c in clients:
            await c.aclose()


async def test_service_limit(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_ip_factor", 100)
    clients = [from_ip(f"10.8.0.{i}") for i in range(8)]
    try:
        for c in clients:
            await demo(c)
        for i in range(150):
            assert (await chat(clients[i // 20])).status_code == 200, i
        r = await chat(clients[7])  # its 11th message: only the service cap is reached
        assert r.status_code == 429 and r.json()["code"] == "assistant_service_limit"
        assert r.json()["message"] == "The assistant is resting — try again tomorrow"
    finally:
        for c in clients:
            await c.aclose()


async def test_google_429_before_text_forgiven(client):
    await demo(client)

    async def rate_limited(messages, info):
        raise ModelHTTPError(429, "gemini", body={"error": "RESOURCE_EXHAUSTED"})
        yield  # noqa: unreachable (makes it an async generator)

    with model(rate_limited):
        r = await chat(client)
    assert r.status_code == 200
    assert events(r.text) == [("error", {"code": "assistant_resting",
                                         "message": "The assistant is resting — try again tomorrow"})]
    assert await rows() == []
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt).where(Attempt.kind.like("assistant_%"))) == 0
    assert events((await chat(client)).text)[-1] == ("done", {})  # the next message works


async def test_timeout_before_text_forgiven(client, monkeypatch):
    await demo(client)
    monkeypatch.setattr(assistant, "TURN_S", 0.2)

    async def stuck(messages, info):
        await asyncio.sleep(5)
        yield "never"

    with model(stuck):
        r = await chat(client)
    assert [e for e, _ in events(r.text)] == ["error"] and events(r.text)[0][1]["code"] == "assistant_timeout"
    assert await rows() == []


async def test_failure_after_text_is_stored(client):
    await demo(client)

    async def breaks(messages, info):
        name = info.output_tools[0].name
        from pydantic_ai.models.function import DeltaToolCall
        yield {0: DeltaToolCall(name=name, json_args='{"answer": "Your parcel ')}
        await asyncio.sleep(0.01)
        yield {0: DeltaToolCall(json_args="is in the ")}
        raise RuntimeError("connection reset")

    with model(breaks):
        r = await chat(client)
    ev = events(r.text)
    assert "".join(d["text"] for e, d in ev if e == "delta") == "Your parcel is in the "
    assert ev[-1] == ("error", {"code": "assistant_failed", "message": "Something went wrong, try again"})
    stored = await rows()
    assert [(m.role, m.text, m.error) for m in stored] == [
        ("user", "Where is my parcel?", None), ("assistant", "Your parcel is in the ", "assistant_failed")]
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt).where(Attempt.kind == "assistant_user_limit")) == 1


async def test_history_sent_to_model(client):
    me = await demo(client)
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == me["email"]))
        s.add_all(AssistantMessage(user_id=user.id, role="user" if i % 2 == 0 else "assistant", text=f"m{i}",
                                   created_at=T0 + timedelta(seconds=i)) for i in range(25))
        await s.commit()
    seen = []

    async def capture(messages, info):
        seen.extend(messages)
        async for chunk in assistant_fake.reply_chunks(info, {"answer": HELLO, "intent": "other"}):
            yield chunk

    with model(capture):
        assert (await chat(client, "now?")).status_code == 200
    # pydantic-ai merges the last stored question (m24, its answer never came) and the new one into one request
    assert [(type(m), p.content) for m in seen for p in m.parts] == [
        (ModelRequest if i % 2 == 0 else ModelResponse, f"m{i}") for i in range(5, 25)] + [(ModelRequest, "now?")]
    assert all(isinstance(p, UserPromptPart | TextPart) for m in seen for p in m.parts)  # plain text, no tool parts


async def test_clear(client):
    await demo(client)
    async with from_ip("10.7.7.7") as other:
        await demo(other)
        await chat(client)
        await chat(other)
        r = await client.post("/api/assistant/clear")
        assert r.status_code == 204
        assert (await client.get("/api/assistant/messages")).json() == []
        assert len((await other.get("/api/assistant/messages")).json()) == 2


async def test_messages_last_50_oldest_first(client):
    me = await demo(client)
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == me["email"]))
        s.add_all(AssistantMessage(user_id=user.id, role="user", text=f"m{i}", created_at=T0 + timedelta(seconds=i))
                  for i in range(60))
        await s.commit()
    assert [m["text"] for m in (await client.get("/api/assistant/messages")).json()] == [f"m{i}" for i in range(10, 60)]


async def test_rows_deleted_with_user(client):
    me = await demo(client)
    await chat(client)
    async with session_factory() as s:
        await s.execute(delete(User).where(User.email == me["email"]))
        await s.commit()
    assert await rows() == []


async def test_key_never_returned_or_logged(client, monkeypatch, caplog):
    secret = "AIza-test-" + uuid.uuid4().hex
    monkeypatch.setattr(settings, "gemini_api_key", secret)
    monkeypatch.setattr(settings, "assistant_model", "google:gemini-3.5-flash-lite")
    await demo(client)

    async def fails(messages, info):
        raise ModelHTTPError(400, "gemini", body={"error": "bad request"})
        yield  # noqa: unreachable

    caplog.set_level(logging.INFO)
    with model(fails):  # the override keeps the real Google model from ever being called
        r = await chat(client)
    assert events(r.text)[-1][1]["code"] == "assistant_failed"
    assert secret not in r.text and secret not in caplog.text
    assert "Where is my parcel" not in caplog.text  # the question is not logged either
