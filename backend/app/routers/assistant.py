import asyncio
import json
import logging
import math
import time
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, Field, StrictBool
from pydantic_ai.exceptions import (ModelHTTPError, ModelQuotaExceededError, ModelRateLimitError, ModelUnavailableError,
                                    RunTimedOut, UsageLimitExceeded)
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app import assistant, assistant_actions, clock, limits, tracing
from app.assistant import DeltaEvent, Deps, DoneEvent, StatusEvent
from app.auth import CurrentUser
from app.db import SessionDep, session_factory
from app.errors import ApiError, user_gone
from app.limits import Rule, client_ip
from app.models import AssistantAction, AssistantMessage, Order, User
from app.order_actions import parse_id
from app.schemas import Api, Text
from app.settings import settings

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
log = logging.getLogger(__name__)

DAY = timedelta(days=1)
# The kinds are the error codes the chat shows (limits.hit puts the firing rule's kind in `code`).
USER_LIMIT = Rule("assistant_user_limit", 20, DAY)
IP_LIMIT = Rule("assistant_ip_limit", 60, DAY, per_ip=True)
SERVICE_LIMIT = Rule("assistant_service_limit", 150, DAY)  # 1-3 model requests a message (measured 2026-12-19): 450 of 500 a day

RESTING = "The assistant is resting — try again tomorrow"
TEXTS = {
    "assistant_user_limit": "You've used today's messages",
    "assistant_ip_limit": "You've used today's messages",
    "assistant_service_limit": RESTING,
    "assistant_resting": RESTING,
    "assistant_rate_limited": "Too many questions right now — try again in a minute",
    "assistant_overloaded": "The assistant is busy right now — try again in a minute",
    "assistant_timeout": "The assistant took too long, try again",
    "assistant_steps": "Too many steps for one question — try asking it more simply",
    "assistant_failed": "Something went wrong, try again",
}

# ponytail: one API process (M4); several instances need a pg advisory lock.
# user id → its turn's slot [start time, cleared]: the start is reset when the run begins, so the slow pre-run checks
# do not eat into it; a turn whose stream never started (client gone) frees itself after BUSY_S. cleared: "Clear chat"
# was pressed during the turn, so its proposal is not stored (the card would appear in the cleared chat).
_busy: dict[uuid.UUID, list] = {}
BUSY_S = assistant.TURN_S + 10
RETRY_S = (1.0, 3.0)  # pauses before the retries when Google answers 503 before any text; all inside TURN_S


def _release(user_id: uuid.UUID, slot: list) -> None:
    if _busy.get(user_id) is slot:  # a turn that outlived BUSY_S must not free a newer turn's slot
        del _busy[user_id]


def _question(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Enter a question")
    if len(v) > 500:
        raise ValueError("The question must be at most 500 characters")
    return v


class ChatIn(Api):
    message: Annotated[Text, AfterValidator(_question)]
    time_zone: Annotated[str, Field(max_length=100)] | None = None  # IANA zone of the browser; UTC if unknown


class ButtonOut(Api):
    kind: str
    order_id: str | None  # null for "cart"


class DecisionIn(Api):
    confirm: StrictBool  # the button: true = do it, false = keep as is


class LineOut(Api):
    order_id: str | None  # null for add_to_cart
    ok: bool
    text: str  # done: what happened; refused: the server's reason
    amount: float | None  # cancel: refunded now (0: never paid; none while mono processes it); change_address: the
    # new total; add_to_cart: the cart's goods total
    items: int | None = None  # add_to_cart: the cart's units after the add


class ActionOut(Api):
    id: str
    kind: Literal["change_address", "cancel", "add_to_cart"]
    status: Literal["pending", "running", "done", "declined", "expired", "failed"]
    card: dict
    lines: list[LineOut]  # one per order, once done
    message: str | None  # failed: what the user should do
    expires_in_seconds: int  # pending: the time left for the button, at response time; 0 otherwise


def _action_out(a: AssistantAction) -> ActionOut:
    now = clock.now()
    status = assistant_actions.shown(a, now)
    return ActionOut(id=str(a.id), kind=a.kind, status=status, card=a.card,
                     lines=(a.result or []) if status == "done" else [],
                     message=assistant_actions.CHECK if status == "failed" else None,
                     expires_in_seconds=max(0, math.ceil((a.expires_at - now).total_seconds())) if status == "pending" else 0)


class MessageOut(Api):
    id: str
    role: str
    text: str
    button: ButtonOut | None
    sources: list[str]  # headings of the rules sections the answer used
    action: ActionOut | None  # the card the answer proposed, with its current status
    created_at: datetime


async def assistant_user(user: CurrentUser) -> User:
    """A dependency, so these come before the body is validated: session → demo only → configured."""
    if settings.assistant_demo_only and not user.is_demo:
        raise ApiError(403, "The assistant is available in the demo", code="assistant_demo_only")
    if not settings.gemini_api_key and settings.assistant_model != "test":
        raise ApiError(503, "The assistant is not available", code="assistant_unavailable")
    return user


AssistantUser = Annotated[User, Depends(assistant_user)]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _code(e: Exception) -> str:
    # pydantic-ai reads Gemini's 429 body: a quota id with "PerDay" is a ModelQuotaExceededError (back tomorrow),
    # the per-minute one a ModelRateLimitError (a minute's wait)
    if isinstance(e, ModelQuotaExceededError):
        return "assistant_resting"
    if isinstance(e, ModelRateLimitError) or (isinstance(e, ModelHTTPError) and e.status_code == 429):
        return "assistant_rate_limited"
    if isinstance(e, ModelUnavailableError):
        return "assistant_overloaded"
    if isinstance(e, UsageLimitExceeded):
        return "assistant_steps"
    if isinstance(e, RunTimedOut | TimeoutError):
        return "assistant_timeout"
    return "assistant_failed"


async def _turn(user_id: uuid.UUID, slot: list, question: str, tz: str | None, history: list,
                attempts: list[int]):
    sent = ""
    slot[0] = time.monotonic()  # the run starts now
    try:
        async with session_factory() as db:
            asked_at = clock.now()
            tracing.note(langfuse_trace_input=question)
            asked = AssistantMessage(user_id=user_id, role="user", text=question, created_at=asked_at)
            try:
                for i in range(len(RETRY_S) + 1):
                    # A new attempt starts clean: what the last one's tools saw and proposed is dropped.
                    deps = Deps(db=db, user_id=user_id, now=asked_at, tz=assistant.zone(tz))
                    left = assistant.TURN_S - (time.monotonic() - slot[0])  # retries share the one run timeout
                    try:
                        async for e in assistant.run_turn(deps, question, history, timeout=left):
                            if isinstance(e, StatusEvent):
                                yield _sse("status", {"text": e.text})
                            elif isinstance(e, DeltaEvent):
                                sent += e.text
                                yield _sse("delta", {"text": e.text})
                            elif isinstance(e, DoneEvent):
                                done = e
                        break
                    except ModelUnavailableError as e:
                        if sent or i == len(RETRY_S) or left <= RETRY_S[i] + 1:
                            raise
                        log.warning("assistant turn retried: %s", type(e).__name__)
                        await db.rollback()  # a failed tool query must not leave the session aborted
                        await asyncio.sleep(RETRY_S[i])
            except Exception as e:
                code = _code(e)
                tracing.note(error_code=code)
                # The type and status only: the message can carry the provider's response, never logged with the key
                log.warning("assistant turn failed: %s %s -> %s", type(e).__name__,
                            getattr(e, "status_code", ""), code)
                if isinstance(e, UsageLimitExceeded):  # its message holds the limit name and numbers only
                    log.warning("assistant usage limit: %s; tools called: %s", e, deps.tool_names)
                await db.rollback()
                if sent:  # an answer was partly shown: it counts and stays
                    db.add_all([asked, AssistantMessage(user_id=user_id, role="assistant", text=sent, error=code,
                                                        model=settings.assistant_model, created_at=clock.now())])
                    await db.commit()
                else:  # nothing shown: the attempt is forgiven, nothing stored, the user may ask again
                    await limits.forgive(db, attempts)
                yield _sse("error", {"code": code, "message": TEXTS[code]})
                return
            tracing.note(intent=done.reply.intent, langfuse_trace_output=done.reply.answer)
            button = await assistant.checked_button(done.reply, deps)
            # Only headings search_rules returned in this turn, once each, in the model's order.
            sources = list(dict.fromkeys(h for h in done.reply.sources if h in deps.sources))
            # The proposal is written only now, with the answer: the decline of the previous card and the users row
            # (the foreign key) are locked for the commit only, never while the model answers.
            action = None
            if deps.proposal and not slot[1]:
                action = await assistant_actions.propose(db, user_id, *deps.proposal)
            answer = AssistantMessage(
                user_id=user_id, role="assistant", text=done.reply.answer, intent=done.reply.intent,
                order_id=button and button["orderId"] and uuid.UUID(button["orderId"]), button=button and button["kind"],
                tools=done.tools, usage=done.usage, model=settings.assistant_model, messages=done.messages,
                sources=sources or None, action_id=action and action.id, created_at=clock.now())
            db.add_all([asked, answer])
            await db.commit()
            if action:
                try:
                    await assistant_actions.start(action.id)
                except Exception as e:
                    log.warning("assistant action not started: %s", type(e).__name__)
                    action.status, answer.action_id, action = "failed", None, None
                    await db.commit()
            if button:
                yield _sse("button", button)
            if sources:
                yield _sse("sources", {"sources": sources})
            if action:
                yield _sse("confirm", _action_out(action).model_dump(mode="json", by_alias=True))
            # The stored answer: after a validation retry it differs from the streamed deltas; the client shows this.
            yield _sse("done", {"text": done.reply.answer})
    except IntegrityError as e:  # the account was deleted during the turn: its rows cannot be stored
        if not user_gone(e):
            raise
        log.warning("assistant turn not stored: the account is gone")
        yield _sse("error", {"code": "assistant_failed", "message": TEXTS["assistant_failed"]})
    finally:
        _release(user_id, slot)


@router.post("/chat")
async def chat(body: ChatIn, user: AssistantUser, db: SessionDep, request: Request) -> StreamingResponse:
    """Checks that need no model answer as plain JSON errors; then the turn streams as server-sent events."""
    if time.monotonic() - _busy.get(user.id, [-BUSY_S])[0] < BUSY_S:
        raise ApiError(409, "Wait for the answer to your previous message", code="assistant_busy")
    _busy[user.id] = slot = [time.monotonic(), False]
    try:
        try:
            attempts = await limits.hit(db, [(USER_LIMIT, str(user.id)), (IP_LIMIT, client_ip(request)),
                                             (SERVICE_LIMIT, "all")])  # commits
        except ApiError as e:
            e.message = TEXTS.get(e.code, e.message)
            raise
        rows = (await db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == user.id)
                                 .order_by(AssistantMessage.created_at.desc(), AssistantMessage.role)
                                 .limit(assistant.HISTORY))).all()
    except BaseException:
        _release(user.id, slot)
        raise
    return StreamingResponse(tracing.stream(_turn(user.id, slot, body.message, body.time_zone,
                                                  assistant.history_messages(rows[::-1], body.message), attempts), user),
                             media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.get("/messages")
async def messages(user: AssistantUser, db: SessionDep) -> list[MessageOut]:
    """The conversation for the screen: the last 50 messages, oldest first."""
    rows = (await db.execute(select(AssistantMessage, AssistantAction)
                             .outerjoin(AssistantAction, (AssistantAction.id == AssistantMessage.action_id)
                                        & (AssistantAction.user_id == user.id))
                             .where(AssistantMessage.user_id == user.id)
                             .order_by(AssistantMessage.created_at.desc(), AssistantMessage.role).limit(50))).all()
    return [MessageOut(id=str(m.id), role=m.role, text=m.text, created_at=m.created_at,
                       button=ButtonOut(kind=m.button, order_id=m.order_id and str(m.order_id))
                       if m.button == "cart" or m.button and m.order_id else None,
                       sources=m.sources or [], action=a and _action_out(a))
            for m, a in reversed(rows)]


@router.post("/clear", status_code=204)
async def clear(user: AssistantUser, db: SessionDep) -> None:
    """Deletes the messages and declines a card still waiting for its button, also one a running turn proposes."""
    if slot := _busy.get(user.id):
        slot[1] = True
    await db.execute(delete(AssistantMessage).where(AssistantMessage.user_id == user.id))
    await db.execute(update(AssistantAction).where(AssistantAction.user_id == user.id, AssistantAction.status == "pending",
                                                   AssistantAction.expires_at > clock.now()).values(status="declined"))
    await db.commit()


def _result(a: AssistantAction, status: str, names: dict[str, str]) -> str:
    """The message the server adds after the button (no model request): what happened, per order. names: order id →
    tracking number."""
    if status == "declined":
        return {"change_address": "OK, the address stays as it is.", "add_to_cart": "OK, your cart stays as it is."}.get(
            a.kind, "OK, your orders stay as they are.")
    if status != "done":
        return f"Something went wrong. {assistant_actions.CHECK}"
    if a.kind == "add_to_cart":
        (line,) = a.result
        return (f"Done. {line['text']} Check out and pay on the cart screen." if line["ok"]
                else f"Nothing was added to your cart: {line['text'][:1].lower()}{line['text'][1:].rstrip('.')}.")
    if a.kind == "change_address":
        (line,) = a.result
        tn = names[line["order_id"]]
        return (f"Done. {tn} now goes to {a.payload['address']['label']}. The new total is ${line['amount']:,.2f}."
                if line["ok"] else f"The address of {tn} was not changed: {line['text']}")
    done = [x for x in a.result if x["ok"]]
    out = []
    if done:
        out.append(f"Done. {', '.join(names[x['order_id']] for x in done)} {'is' if len(done) == 1 else 'are'} "
                   "cancelled.")
        if refunded := sum(x["amount"] or 0 for x in done):
            out.append(f"${refunded:,.2f} is refunded.")
        if any(x["amount"] is None for x in done):  # mono: its answer comes later
            out.append("Your refund is being processed.")
    out += [f"{names[x['order_id']]} was not cancelled: {x['text'].rstrip('.')}." for x in a.result if not x["ok"]]
    return " ".join(out)


@router.post("/actions/{action_id}")
async def decide(action_id: str, body: DecisionIn, user: AssistantUser, db: SessionDep) -> ActionOut:
    """The card's button. No model request and no message limit. The action runs at most once: a second press, a
    press after 5 minutes or after "Keep as is" runs nothing and answers the action's current state."""
    aid, started = parse_id(action_id), time.time_ns()
    a, claimed = await assistant_actions.decide(db, user.id, aid, body.confirm) if aid else (None, False)
    if not a:
        raise ApiError(404, "Action not found")
    out = _action_out(a)
    if claimed and body.confirm:
        tracing.action(user, a.kind, out.status, started)
    if claimed:  # only the press that ran it tells the chat what happened
        ids = ([] if a.kind == "add_to_cart" else [a.payload["order"]] if a.kind == "change_address"
               else a.payload["orders"])
        names = {str(i): tn for i, tn in await db.execute(
            select(Order.id, Order.tracking_number).where(Order.id.in_([uuid.UUID(x) for x in ids]),
                                                          Order.user_id == user.id))}
        names = {x: names.get(x, "The order") for x in ids}
        db.add(AssistantMessage(user_id=user.id, role="assistant", text=_result(a, out.status, names),
                                intent={"change_address": "address", "cancel": "cancel"}.get(a.kind, "other"),
                                created_at=clock.now()))
        await db.commit()
    return out
