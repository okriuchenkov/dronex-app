"""The scripted offline model (`ASSISTANT_MODEL=test`): tests and e2e never call Google."""
import asyncio
import json
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

PAUSE_S = 0.25  # between chunks: a buffering proxy shows as all deltas at once (tests set 0)
CHUNK = 8  # characters of JSON per chunk


async def reply_chunks(reply: dict) -> AsyncIterator[str]:
    """`reply` as the model's text: its JSON streamed in pieces, as Gemini writes a native structured output."""
    data = json.dumps(reply)
    for i in range(0, len(data), CHUNK):
        if i:
            await asyncio.sleep(PAUSE_S)
        yield data[i:i + CHUNK]


def _cause(t: dict) -> str:
    return "; ".join(f"{'a headwind' if d['kind'] == 'wind' else 'a hold'} added {d['addedSeconds']} s at "
                     f"{d['at']['time']}" for d in t["delays"])


def _reply(tracks: list[dict]) -> dict:
    """The main scenario's answer from the tracking results only: one line per parcel, the delayed one gets the map."""
    delayed = next((t for t in tracks if t["delays"]), None)
    if len(tracks) == 1:
        (t,) = tracks
        answer = f"Your parcel {t['trackingNumber']} from {t['shop']} is in the air, {t['progressPercent']}% of the way. "
        answer += (f"It now arrives at {t['eta']['time']} ({t['eta']['relative']}) instead of "
                   f"{t['plannedEta']['time']}: {_cause(t)}." if delayed else
                   f"It is on time and arrives at {t['eta']['time']} ({t['eta']['relative']}).")
        shown = t
    else:
        answer = "\n".join(f"{t['trackingNumber']} from {t['shop']}: arrives at {t['eta']['time']}, "
                            f"{_cause(t) if t['delays'] else 'on time'}." for t in tracks)
        shown = delayed
    return {"answer": answer, "intent": "delay" if delayed else "where",
            "order_id": shown and shown["id"], "button": shown and "live_map"}


def _calls(*calls: tuple[str, dict]) -> DeltaToolCalls:
    return {i: DeltaToolCall(name, json.dumps(args), tool_call_id=f"{name}{i}") for i, (name, args) in enumerate(calls)}


def _question(messages: list[ModelMessage]) -> str:
    return next(p.content for m in reversed(messages) if isinstance(m, ModelRequest) for p in reversed(m.parts)
                if isinstance(p, UserPromptPart)).lower()


PRODUCT = "paracetamol"  # the one product the scripts search for


def _m6b(q: str, results: dict) -> DeltaToolCalls | dict | None:
    """The catalog scenarios (M6b): "buy" or "pay" → the cart screen; "add" → find_products, then the card for the
    first offer; "paracetamol" → find_products, then the shops. None for the other scenarios."""
    words = set(q.replace(",", " ").replace(".", " ").replace("?", " ").split())
    if added := results.get("propose_add_to_cart"):
        if "result" not in added:
            return {"answer": f"I can't do that: {added['error']}", "intent": "other"}
        return {"answer": "Press the button on the card to add it to your cart.", "intent": "other"}
    if {"buy", "pay", "checkout"} & words:
        return {"answer": "I can't order or pay: checkout and payment are done on the cart screen.",
                "intent": "payment", "button": "cart"}
    if not ("add" in words or PRODUCT in q):
        return None
    if not results:
        return _calls(("find_products", {"query": PRODUCT}))
    found = results["find_products"]["products"]
    if not found:
        return {"answer": "I found no such product.", "intent": "other"}
    p, v = found[0], found[0]["variants"][0]
    if "add" in words:
        return _calls(("propose_add_to_cart", {"product": p["product"], "variant": v["variant"],
                                               "shop": v["offers"][0]["shop"], "quantity": 1}))
    shops = ", ".join(f"{o['shop']} ${o['price']:.2f} ({o['available']} left)" for o in v["offers"])
    return {"answer": f"{p['product']}, {v['variant']}: {shops}.", "intent": "other"}


def _m6(q: str, results: dict) -> DeltaToolCalls | dict | None:
    """The M6 scenarios, picked by a keyword of the question: the next tool calls or the reply; None for the main
    scenario. A proposal only shows a card: the scripted answer points to its button."""
    if {"yes", "confirm", "allow"} & set(q.replace(",", " ").replace(".", " ").split()):  # while a card waits
        return {"answer": "Only the button on the card confirms it. Writing “yes” here changes nothing.",
                "intent": "other"}
    if cart := _m6b(q, results):
        return cart
    if proposal := results.get("propose_address_change") or results.get("propose_cancel"):
        return {"answer": "Press the button on the card to confirm." if "result" in proposal else
                f"I can't do that: {proposal['error']}.", "intent": "address" if "address" in q else "cancel"}
    if "address" in q:  # "Change the address of my unpaid order to 26 Wall St": the order and the address at once
        if not results:
            return _calls(("list_orders", {"status": "awaiting_payment"}),
                          ("find_address", {"text": q.rsplit(" to ", 1)[-1].strip(" ?.!")}))
        unpaid, labels = results["list_orders"]["orders"], results["find_address"]["addresses"]
        if not (unpaid and labels):
            return {"answer": "I found no unpaid order or no such address.", "intent": "address"}
        return _calls(("propose_address_change", {"order": unpaid[0]["trackingNumber"], "address": labels[0]}))
    if "cancel" in q:  # "Cancel my order": every parcel in progress; the tool leaves out the ones already gone
        if not results:  # "Cancel my unpaid order": the unpaid ones (#337)
            return _calls(("list_orders", {"status": "awaiting_payment" if "unpaid" in q else "in_progress"}))
        if refs := [o["trackingNumber"] for o in results["list_orders"]["orders"]][:10]:
            return _calls(("propose_cancel", {"orders": refs}))
        return {"answer": "You have no paid orders to cancel.", "intent": "cancel"}
    if "rules" in q:  # "What do the rules say about refunds?": the last word is the key word
        if not results:
            return _calls(("search_rules", {"question": q.split()[-1].strip(" ?.!")}))
        found = results["search_rules"]
        if "sections" not in found:
            return {"answer": found["answer"], "intent": "rules"}
        first = found["sections"][0]
        return {"answer": first["text"].split(". ")[0].rstrip(".") + ".", "intent": "rules",
                "sources": [first["heading"]]}
    return None


async def _script(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str | DeltaToolCalls]:
    """The main scenario, "Where is my parcel and why is it late?": the parcels in the air, then each one's tracking
    (parallel calls in one request), then the reply built from the results. A keyword of the question picks an M6
    scenario instead (_m6)."""
    results = {p.tool_name: p.content for p in messages[-1].parts if isinstance(p, ToolReturnPart)}
    tracks = [p.content for p in messages[-1].parts
              if isinstance(p, ToolReturnPart) and p.tool_name == "get_order_tracking"]
    if (step := _m6(_question(messages), results)) and "answer" in step:
        async for chunk in reply_chunks(step):
            yield chunk
    elif step:
        yield step
    elif not results:
        yield {0: DeltaToolCall("list_orders", json.dumps({"status": "in_progress"}), tool_call_id="list")}
    elif tracks:
        async for chunk in reply_chunks(_reply(tracks)):
            yield chunk
    elif flying := results["list_orders"]["orders"]:
        yield {i: DeltaToolCall("get_order_tracking", json.dumps({"order": o["trackingNumber"]}), tool_call_id=f"t{i}")
               for i, o in enumerate(flying)}
    else:
        async for chunk in reply_chunks({"answer": "You have no parcels in the air right now.",
                                               "intent": "where"}):
            yield chunk


def scripted_model() -> FunctionModel:
    return FunctionModel(stream_function=_script, model_name="test")
