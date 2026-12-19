import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic_ai._model_errors import google_status_error
from pydantic_ai.exceptions import ModelHTTPError, ModelUnavailableError
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from sqlalchemy import delete, func, select

from app import assistant, assistant_actions, assistant_fake, limits
from app.routers import assistant as assistant_router
from app.db import session_factory
from app.models import AssistantAction, AssistantMessage, Attempt, User
from app.settings import settings
from test_auth import register
from test_demo import catalog, demo, from_ip  # noqa: F401 (catalog: autouse fixture)
from test_fleet import demo_with_waiting_order

HELLO = "Hello from the test model."
T0 = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0)


async def hello(messages, info):
    async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
        yield chunk


@pytest.fixture(autouse=True)
def hello_model():
    """These tests are about the endpoint, not the tools: a model that only says hello (overridden again per test)."""
    with model(hello):
        yield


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
    seen = []

    async def text_reply(messages, info):
        seen.append(info)
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
            yield chunk

    with model(text_reply):
        r = await chat(client)
    # The reply is the model's streamed text (Gemini sends an output tool call's args in one piece), tools stay on
    (info,) = seen
    assert info.model_request_parameters.output_mode == "native" and not info.output_tools
    assert info.allow_text_output and info.function_tools
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["x-accel-buffering"] == "no"
    ev = events(r.text)
    deltas = [d["text"] for e, d in ev if e == "delta"]
    assert len(deltas) >= 3 and "".join(deltas) == HELLO
    assert ev[-1] == ("done", {"text": HELLO}) and {e for e, _ in ev} == {"delta", "done"}

    listed = (await client.get("/api/assistant/messages")).json()
    assert [(m["role"], m["text"], m["button"]) for m in listed] == [
        ("user", "Where is my parcel?", None), ("assistant", HELLO, None)]
    assert set(listed[0]) == {"id", "role", "text", "button", "sources", "action", "createdAt"}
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
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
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


@asynccontextmanager
async def gated():
    """A model that waits per question: `ready(q)` returns once the run for q reaches the model, `go(q)` lets it
    answer. On the way out every gate opens and every request started with `send` is awaited, so a failing assertion
    leaves no request holding a DB transaction (the table cleanup would wait on it forever)."""
    started, gates, tasks = {}, {}, []
    ev = lambda d, q: d.setdefault(q, asyncio.Event())  # noqa: E731

    async def stream(messages, info):
        q = messages[-1].parts[-1].content
        ev(started, q).set()
        await asyncio.wait_for(ev(gates, q).wait(), 5)
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
            yield chunk

    def send(client, q):
        tasks.append(asyncio.create_task(chat(client, q)))
        return tasks[-1]

    g = SimpleNamespace(send=send, ready=lambda q: asyncio.wait_for(ev(started, q).wait(), 5),
                        go=lambda q: ev(gates, q).set())
    try:
        with model(stream):
            yield g
    finally:
        for q in {*started, *gates}:
            ev(gates, q).set()
        await asyncio.gather(*tasks, return_exceptions=True)


async def test_stale_turn_keeps_newer_slot(client):
    await demo(client)
    async with gated() as g:
        a = g.send(client, "A")
        await g.ready("A")
        (slot,) = assistant_router._busy.values()
        slot[0] -= assistant_router.BUSY_S + 1  # A has run past BUSY_S: its slot counts as free
        b = g.send(client, "B")
        await g.ready("B")
        g.go("A")
        assert (await a).status_code == 200  # A's finally must not free B's slot
        r = await chat(client, "C")
        assert r.status_code == 409 and r.json()["code"] == "assistant_busy"
        g.go("B")
        assert (await b).status_code == 200
    assert assistant_router._busy == {}


async def test_slow_checks_do_not_shorten_the_turn(client, monkeypatch):
    await demo(client)
    monkeypatch.setattr(assistant_router, "BUSY_S", 1.0)
    real_hit = limits.hit

    async def slow_hit(*args):  # the limits lock and the history query before the run
        await asyncio.sleep(0.7)
        return await real_hit(*args)

    monkeypatch.setattr(assistant_router.limits, "hit", slow_hit)
    async with gated() as g:
        first = g.send(client, "A")
        await g.ready("A")
        await asyncio.sleep(0.5)  # 1.2 s after A arrived, 0.5 s after its run started
        r = await chat(client, "B")
        assert r.status_code == 409 and r.json()["code"] == "assistant_busy"
        g.go("A")
        assert (await first).status_code == 200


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


def gemini_429(quota_id: str):
    """A Gemini API 429 as GoogleModel raises it, the body shaped as Google sends it."""
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota.",
                      "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                                   "violations": [{"quotaId": quota_id}]},
                                  {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "41s"}]}}
    return google_status_error("gemini", status_code=429, status="RESOURCE_EXHAUSTED", message=body["error"]["message"],
                               body=body, headers=None)


@pytest.mark.parametrize("error, code, message", [
    (gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), "assistant_rate_limited",
     "Too many questions right now — try again in a minute"),
    (ModelHTTPError(429, "gemini", body={"error": "RESOURCE_EXHAUSTED"}), "assistant_rate_limited",
     "Too many questions right now — try again in a minute"),
    (gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), "assistant_resting",
     "The assistant is resting — try again tomorrow"),
])
async def test_google_429_before_text_forgiven(client, error, code, message):
    await demo(client)

    async def rate_limited(messages, info):
        raise error
        yield  # noqa: unreachable (makes it an async generator)

    with model(rate_limited):
        r = await chat(client)
    assert r.status_code == 200
    assert events(r.text) == [("error", {"code": code, "message": message})]
    assert await rows() == []
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt).where(Attempt.kind.like("assistant_%"))) == 0
    assert events((await chat(client)).text)[-1] == ("done", {"text": HELLO})  # the next message works


def flaky(failures: int, after_text: str = ""):
    """A model that is unavailable `failures` times (optionally after some text), then answers; `calls` counts attempts."""
    calls = []

    async def stream(messages, info):
        calls.append(1)
        if len(calls) <= failures:
            if after_text:
                yield after_text
                await asyncio.sleep(0.01)
            raise ModelUnavailableError("gemini", "503 UNAVAILABLE")
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
            yield chunk

    return stream, calls


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(assistant_router, "RETRY_S", (0.0, 0.0))


async def test_unavailable_once_is_retried(client, no_wait):
    await demo(client)
    stream, calls = flaky(1)
    with model(stream):
        r = await chat(client)
    assert events(r.text)[-1] == ("done", {"text": HELLO})
    assert len(calls) == 2
    assert [m.role for m in await rows()] == ["user", "assistant"]


async def test_unavailable_always_is_overloaded_and_forgiven(client, no_wait):
    await demo(client)
    stream, calls = flaky(9)
    with model(stream):
        r = await chat(client)
    assert events(r.text) == [("error", {"code": "assistant_overloaded",
                                         "message": "The assistant is busy right now — try again in a minute"})]
    assert len(calls) == 3
    assert await rows() == []
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt).where(Attempt.kind.like("assistant_%"))) == 0


async def test_unavailable_after_text_is_not_retried(client, no_wait):
    await demo(client)
    stream, calls = flaky(9, '{"answer": "Your parcel ')
    with model(stream):
        r = await chat(client)
    assert events(r.text)[-1][1]["code"] == "assistant_overloaded"
    assert len(calls) == 1
    assert [(m.role, m.text, m.error) for m in await rows()] == [
        ("user", "Where is my parcel?", None), ("assistant", "Your parcel ", "assistant_overloaded")]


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
        yield '{"answer": "Your parcel '
        await asyncio.sleep(0.01)
        yield "is in the "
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
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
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


@pytest.mark.parametrize("breaks", [False, True])
async def test_account_deleted_mid_turn_ends_with_error_event(client, caplog, breaks):
    """The deletion commits while the model answers: the turn's rows cannot be stored (foreign key to users). The
    stream ends with the usual error event, nothing is logged with a traceback. breaks: the model fails after text."""
    me = await demo(client)

    async def deletes_user(messages, info):
        async with session_factory() as s, s.begin():
            await s.execute(delete(User).where(User.email == me["email"]))
        async for chunk in assistant_fake.reply_chunks({"answer": HELLO, "intent": "other"}):
            yield chunk
        if breaks:
            raise RuntimeError("connection reset")

    caplog.set_level(logging.INFO)
    with model(deletes_user):
        r = await chat(client)
    assert r.status_code == 200
    assert events(r.text)[-1] == ("error", {"code": "assistant_failed", "message": "Something went wrong, try again"})
    assert await rows() == []
    assert not [rec for rec in caplog.records if rec.levelno >= logging.ERROR or rec.exc_info]


# M6: the card of a proposal in the stream and in the list, the button, "Clear chat"

def proposing(after=None):
    """A model that proposes cancelling the user's first paid order not yet taken off, then answers. after(n): called
    at the start of the n-th model request (1-based), e.g. to fail it."""
    calls = []

    async def stream(messages, info):
        calls.append(1)
        if after:
            after(len(calls))
        returns = {p.tool_name: p.content for p in messages[-1].parts if isinstance(p, ToolReturnPart)}
        if "list_orders" in returns:
            ids = [o["id"] for o in returns["list_orders"]["orders"]]
            yield {0: DeltaToolCall("propose_cancel", json.dumps({"orders": ids}), tool_call_id="p")}
        elif "propose_cancel" in returns:
            async for chunk in assistant_fake.reply_chunks({"answer": "Press the button on the card.",
                                                            "intent": "cancel"}):
                yield chunk
        else:
            yield {0: DeltaToolCall("list_orders", json.dumps({"status": "in_progress"}), tool_call_id="l")}

    return stream, calls


async def pending_card(client, clock):
    o, _ = await demo_with_waiting_order(client, clock)
    stream, _ = proposing()
    with model(stream):
        ev = events((await chat(client, "cancel it")).text)
    (card,) = [d for e, d in ev if e == "confirm"]
    return o, card


async def action_rows():
    async with session_factory() as s:
        return list(await s.scalars(select(AssistantAction).order_by(AssistantAction.created_at)))


async def test_card_listed_with_its_status(client, clock):
    o, card = await pending_card(client, clock)
    assert set(card) == {"id", "kind", "status", "card", "lines", "message", "expiresInSeconds"} and card["status"] == "pending"
    assert 295 <= card["expiresInSeconds"] <= 300
    listed = (await client.get("/api/assistant/messages")).json()
    assert listed[-1]["action"] == card and listed[0]["action"] is None and listed[-1]["sources"] == []
    clock.advance(301)
    last = (await client.get("/api/assistant/messages")).json()[-1]["action"]
    assert last["status"] == "expired" and last["expiresInSeconds"] == 0


async def test_button_adds_result_without_model_or_limit(client, clock):
    o, card = await pending_card(client, clock)

    async def never(messages, info):
        raise AssertionError("the button must not call the model")
        yield  # noqa: unreachable

    clock.advance(1)
    async with session_factory() as s:
        used = await s.scalar(select(func.count()).select_from(Attempt))
    with model(never):
        r = await client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": True})
        assert r.status_code == 200 and r.json()["status"] == "done", r.text
        again = await client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": True})
        assert again.json()["status"] == "done"
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Attempt)) == used  # no limit used up
    listed = (await client.get("/api/assistant/messages")).json()
    tn = card["card"]["orders"][0]["trackingNumber"]
    refund = card["card"]["totalRefund"]
    assert [m["text"] for m in listed[-2:]] == ["Press the button on the card.",
                                               f"Done. {tn} is cancelled. ${refund:,.2f} is refunded."]
    assert listed[-2]["action"]["status"] == "done" and listed[-2]["action"]["lines"][0]["ok"]
    assert listed[-1]["action"] is None and len(listed) == 3  # one result message for two presses


async def test_button_works_when_the_messages_are_used_up(client, clock, monkeypatch):
    o, card = await pending_card(client, clock)
    monkeypatch.setattr(assistant_router, "USER_LIMIT", limits.Rule("assistant_user_limit", 1, timedelta(days=1)))
    assert (await chat(client)).status_code == 429
    clock.advance(1)
    r = await client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": False})
    assert r.json()["status"] == "declined"
    assert (await client.get("/api/assistant/messages")).json()[-1]["text"] == "OK, your orders stay as they are."


async def test_clear_declines_the_pending_action(client, clock):
    o, card = await pending_card(client, clock)
    assert (await client.post("/api/assistant/clear")).status_code == 204
    assert [a.status for a in await action_rows()] == ["declined"]
    r = await client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": True})
    assert r.json()["status"] == "declined"
    assert (await client.get("/api/assistant/messages")).json() == []  # no result message: nothing was claimed


async def test_unavailable_after_a_proposal_shows_one_card(client, clock, no_wait):
    """Google answers 503 after the proposal tool ran: the retry rolls the proposal back, so the repeated turn
    stores one pending action and shows one card."""
    o, _ = await demo_with_waiting_order(client, clock)

    def fail_third_request_once(n):
        if n == 3:
            raise ModelUnavailableError("gemini", "503 UNAVAILABLE")

    stream, calls = proposing(fail_third_request_once)
    with model(stream):
        ev = events((await chat(client, "cancel it")).text)
    assert len(calls) == 6 and ev[-1][0] == "done"
    (card,) = [d for e, d in ev if e == "confirm"]
    assert [(str(a.id), a.status) for a in await action_rows()] == [(card["id"], "pending")]


async def test_thread_that_cannot_start_shows_no_card(client, clock, monkeypatch, caplog):
    o, _ = await demo_with_waiting_order(client, clock)

    async def broken(action_id):
        raise OSError("checkpoint database down")

    monkeypatch.setattr(assistant_actions, "start", broken)
    stream, _ = proposing()
    with model(stream):
        ev = events((await chat(client, "cancel it")).text)
    assert "confirm" not in [e for e, _ in ev] and ev[-1][0] == "done"
    assert [a.status for a in await action_rows()] == ["failed"]
    assert (await client.get("/api/assistant/messages")).json()[-1]["action"] is None
    assert "assistant action not started: OSError" in caplog.text


@asynccontextmanager
async def proposal_waiting():
    """A turn whose proposal tool has run and whose answer waits: yields (proposed, go, turn). On the way out the
    answer is let go and the turn awaited."""
    proposed, go = asyncio.Event(), asyncio.Event()

    stream, _ = proposing()

    async def gated(messages, info):
        if any(isinstance(p, ToolReturnPart) and p.tool_name == "propose_cancel" for p in messages[-1].parts):
            proposed.set()
            await asyncio.wait_for(go.wait(), 10)
        async for chunk in stream(messages, info):
            yield chunk

    turn = []
    try:
        with model(gated):
            yield proposed, go, turn
            go.set()
            if turn:
                await turn[0]
    finally:
        go.set()
        await asyncio.gather(*turn, return_exceptions=True)


async def test_old_card_press_not_blocked_by_a_new_proposal(client, clock):
    """Remark 1 of the review: a turn writes its proposal (and declines the previous card) only at its commit, so a
    press on the previous card while the model still answers is not held by that turn's locks."""
    o, card = await pending_card(client, clock)
    async with proposal_waiting() as (proposed, go, turn):
        turn.append(asyncio.create_task(chat(client, "cancel it again")))
        await asyncio.wait_for(proposed.wait(), 10)
        r = await asyncio.wait_for(client.post(f"/api/assistant/actions/{card['id']}", json={"confirm": True}), 5)
        assert r.json()["status"] == "done", r.text
        assert [a.status for a in await action_rows()] == ["done"]  # the new proposal is not stored yet
    ev = events(turn[0].result().text)
    assert [d for e, d in ev if e == "confirm"]  # stored with the answer
    assert sorted(a.status for a in await action_rows()) == ["done", "pending"]


async def test_clear_during_a_turn_stores_no_card(client, clock):
    """Remark 6: "Clear chat" pressed while a turn runs; that turn's proposal is not stored and no card appears."""
    o, _ = await demo_with_waiting_order(client, clock)
    async with proposal_waiting() as (proposed, go, turn):
        turn.append(asyncio.create_task(chat(client, "cancel it")))
        await asyncio.wait_for(proposed.wait(), 10)
        assert (await client.post("/api/assistant/clear")).status_code == 204
    ev = events(turn[0].result().text)
    assert "confirm" not in [e for e, _ in ev] and ev[-1][0] == "done"
    assert await action_rows() == []
    assert all(m["action"] is None for m in (await client.get("/api/assistant/messages")).json())
