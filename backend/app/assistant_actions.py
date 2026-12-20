"""Actions the assistant proposes and the user confirms with a button: change the address of an unpaid order, cancel
orders (M6: paid ones before takeoff, with a refund; #337: never-paid ones, dropped), add a product to the cart
(M6b: cart.add, under the user's lock, no order). Who may run an action is decided by its row in assistant_actions
(decide's claim), never by LangGraph: a node starts again from its beginning after interrupt(), and parallel resumes
of one thread both run (seen with 1.3.4). The graph only describes the flow: confirm → execute or decline; its state
is the action id and the decision, so the checkpoint tables hold nothing personal. The thread id is the action id.
Locks: the claim commits `running` before any order is locked; then one transaction and one order lock at a time
(order_actions), never two orders and never the fleet, so a breakdown (the fleet, then its orders) cannot deadlock."""
import logging
import uuid
from datetime import datetime, timedelta
from typing import TypedDict

import app.assistant  # noqa: F401  (LANGSMITH_TRACING=false is set there, before any graph runs)
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import cart, clock, order_actions, payments
from app.db import parse_db_url, session_factory
from app.errors import ApiError
from app.models import AssistantAction, Stock, User
from app.settings import settings

log = logging.getLogger(__name__)
TTL = timedelta(minutes=5)  # the button works this long
RUN_S = 120  # a claimed action still `running` after this: the API died in the middle
CHECK = "Check your orders."
PAID_SINCE = "This order has been paid since the card was shown. Ask again to cancel it."


class State(TypedDict):
    action_id: str
    confirm: bool | None


def _confirm(state: State) -> dict:
    return {"confirm": interrupt("confirm")}  # nothing else here: the node runs again from its start on resume


async def _add_to_cart(action: AssistantAction) -> dict:
    """cart.add in one transaction: it checks the shelf row (the user's own), the shop and the quantity again. The
    card replaces only the cart it named (payload `replace`: that shop's id or None): a cart that moved to another
    shop since is refused and kept, and so is one whose lines are no longer the ones the card named (`cart`)."""
    p, line = action.payload, {"order_id": None, "ok": False, "text": "Check your cart.", "amount": None}
    try:
        async with session_factory() as db:
            user = await db.get(User, action.user_id)
            stock_id = uuid.UUID(p["stock"])
            await cart.lock(db, user)  # cart.add takes it again in this transaction: the cart cannot change between
            here = await cart.get(db, user)
            now = here.shop
            target = await db.scalar(select(Stock.shop_id).where(Stock.id == stock_id))
            if now and target and now.id not in (str(target), p["replace"]):
                raise ApiError(409, f"Your cart changed and now has items from {now.name}", code="cart_other_shop")
            if now and now.id == p["replace"] and p.get("cart") != cart.fingerprint(here):  # not what the card said
                raise ApiError(409, f"Your cart from {now.name} changed. Ask again.", code="cart_changed")
            got = await cart.add(db, user, stock_id, p["quantity"], replace=bool(now) and now.id == p["replace"])
    except ApiError as e:
        return line | {"text": e.message}
    except Exception as e:  # e.g. the account was deleted meanwhile
        log.warning("assistant action step failed: %s", type(e).__name__)
        return line
    items = ", ".join(f"{x.quantity} × {x.product}, {x.variant}" for x in got.lines)
    return line | {"ok": True, "amount": got.goods_total,
                   "items": sum(x.quantity for x in got.lines),  # #335: the card states it from history
                   "text": f"Your cart from {got.shop.name}: {items}. Goods ${got.goods_total:,.2f}."}


async def _execute(state: State) -> dict:
    """The rules are checked again by order_actions, under each order's lock. One refusal does not stop the others."""
    async with session_factory() as db:
        action = await db.get(AssistantAction, uuid.UUID(state["action_id"]))
    if not action or action.status != "running":  # resumed by something that did not claim the action
        return {}
    p, lines = action.payload, []
    if action.kind == "add_to_cart":
        lines.append(await _add_to_cart(action))
    for order_id in ([] if action.kind == "add_to_cart" else [p["order"]] if action.kind == "change_address"
                     else p["orders"]):
        line = {"order_id": order_id, "ok": False, "text": CHECK, "amount": None}
        lines.append(line)
        try:
            async with session_factory() as db:  # its own transaction: the order's lock is gone before the next one
                user = await db.get(User, action.user_id)
                if action.kind == "cancel":  # as the order screen's router: never paid → dropped, no refund (#337)
                    o = await order_actions.own(db, order_id, user)
                    unpaid = o.paid_at is None
                    if not unpaid and order_id in p.get("unpaid", ()):  # the user agreed to drop it, not to a refund
                        raise ApiError(409, PAID_SINCE)
                    order = await (order_actions.cancel_unpaid if unpaid else order_actions.cancel)(db, user, order_id)
                else:
                    if type(p.get("version")) is not int:  # same_version() skips None: never change unchecked
                        raise ApiError(409, order_actions.ORDER_CHANGED)
                    order = await order_actions.change_address(
                        db, user, order_id, order_actions.AddressIn(**p["address"]), p["version"])
                total = payments.total_usd(order)
        except ApiError as e:
            line["text"] = e.message
            continue
        except Exception as e:  # e.g. the account was deleted meanwhile; the other orders still get their turn
            log.warning("assistant action step failed: %s", type(e).__name__)
            continue
        line["ok"] = True
        if action.kind == "cancel" and unpaid:
            line["amount"], line["text"] = 0.0, "Nothing was charged."
        elif order.payment_status == "cancelling":  # mono: the money is back when mono says so
            line["text"] = "Your refund is being processed."
        else:
            line["amount"] = float(total)
            line["text"] = (f"${total:,.2f} refunded." if action.kind == "cancel"
                            else f"New total ${total:,.2f}. Pay on the order screen.")
    async with session_factory() as db:
        await db.execute(update(AssistantAction).where(AssistantAction.id == action.id, AssistantAction.status == "running")
                         .values(status="done", result=lines))
        await db.commit()
    return {}


def _decline(state: State) -> dict:
    return {}  # the claim has already written `declined`


_flow = StateGraph(State)
_flow.add_node("confirm", _confirm)
_flow.add_node("execute", _execute)
_flow.add_node("decline", _decline)
_flow.add_edge(START, "confirm")
_flow.add_conditional_edges("confirm", lambda s: "execute" if s["confirm"] is True else "decline", ["execute", "decline"])
_flow.add_edge("execute", END)
_flow.add_edge("decline", END)


def checkpoint_url() -> str:
    """DATABASE_URL for psycopg (the checkpointer's driver): no +asyncpg, and asyncpg's ssl= is libpq's sslmode=."""
    url = parse_db_url(settings.database_url).set(drivername="postgresql")
    query = {("sslmode" if k == "ssl" else k): v for k, v in url.query.items()}
    return url.set(query=query).render_as_string(hide_password=False)


def _saver():
    # ponytail: a connection (and a compiled graph) per call, as db.py does; a pool when load matters.
    return AsyncPostgresSaver.from_conn_string(checkpoint_url())


def _thread(action_id: uuid.UUID) -> dict:
    return {"configurable": {"thread_id": str(action_id)}}


async def setup() -> None:
    """Create the checkpointer's own tables (checkpoint*; not in Alembic). Safe to run again: the API calls it at
    every start (main.lifespan)."""
    async with _saver() as saver:
        await saver.setup()


async def _sweep(saver: AsyncPostgresSaver) -> int:
    rows = await (await saver.conn.execute(
        "SELECT DISTINCT thread_id FROM checkpoints WHERE thread_id NOT IN (SELECT id::text FROM assistant_actions"
        " WHERE status IN ('pending', 'running') AND expires_at > %s)", (clock.now(),))).fetchall()
    for r in rows:
        await saver.adelete_thread(r["thread_id"])
    return len(rows)


async def sweep() -> int:
    """Delete the threads with no live action: declined by a newer proposal, expired, of a deleted account."""
    async with _saver() as saver:
        return await _sweep(saver)


async def propose(db: AsyncSession, user_id: uuid.UUID, kind: str, payload: dict, card: dict) -> AssistantAction:
    """Store a proposal; it changes no order. The user's previous one, if it still waits, is declined. The caller
    commits and then calls start()."""
    now = clock.now()
    await db.execute(update(AssistantAction).where(AssistantAction.user_id == user_id, AssistantAction.status == "pending",
                                                   AssistantAction.expires_at > now).values(status="declined"))
    action = AssistantAction(id=uuid.uuid4(), user_id=user_id, kind=kind, payload=payload, card=card,
                             status="pending", created_at=now, expires_at=now + TTL)
    db.add(action)
    await db.flush()
    return action


async def start(action_id: uuid.UUID) -> None:
    """After the proposal is committed: run its thread up to the interrupt, where it waits for the button."""
    async with _saver() as saver:
        await _flow.compile(checkpointer=saver).ainvoke({"action_id": str(action_id), "confirm": None},
                                                        _thread(action_id))
        await _sweep(saver)  # the thread of the proposal this one declined


async def decide(db: AsyncSession, user_id: uuid.UUID, action_id: uuid.UUID,
                 confirm: bool) -> tuple[AssistantAction | None, bool]:
    """The button. One UPDATE claims the action; whoever gets no row runs nothing and gets the action as it is now
    (None: not this user's) and False. The answer's status is shown(); a claimed confirm has run to its end by then."""
    now = clock.now()
    mine = (AssistantAction.id == action_id, AssistantAction.user_id == user_id)
    to = {"status": "running", "expires_at": now + timedelta(seconds=RUN_S)} if confirm else {"status": "declined"}
    claimed = await db.scalar(update(AssistantAction).where(*mine, AssistantAction.status == "pending",
                                                            AssistantAction.expires_at > now)
                              .values(**to).returning(AssistantAction.id))
    await db.commit()  # `running` is committed before any order is locked
    if claimed:
        try:
            async with _saver() as saver:
                try:
                    await _flow.compile(checkpointer=saver).ainvoke(Command(resume=confirm), _thread(action_id))
                finally:
                    await saver.adelete_thread(str(action_id))
        except Exception as e:
            log.warning("assistant action %s did not finish: %s", action_id, type(e).__name__)
        # Still `running`: execute did not reach its end (a lost thread, the database). Never run again.
        await db.execute(update(AssistantAction).where(*mine, AssistantAction.status == "running").values(status="failed"))
        await db.commit()
    return await db.scalar(select(AssistantAction).where(*mine)), claimed is not None


def shown(action: AssistantAction, now: datetime) -> str:
    """The status the user sees: a stored `pending` or `running` past its time is `expired` or `failed`."""
    if action.expires_at <= now and action.status in ("pending", "running"):
        return "expired" if action.status == "pending" else "failed"
    return action.status
