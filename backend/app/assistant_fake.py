"""The scripted offline model (`ASSISTANT_MODEL=test`): tests and e2e never call Google."""
import asyncio
import json
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

PAUSE_S = 0.25  # between chunks: a buffering proxy shows as all deltas at once (tests set 0)
CHUNK = 8  # characters of JSON per chunk


async def reply_chunks(info: AgentInfo, reply: dict) -> AsyncIterator[DeltaToolCalls]:
    """`reply` as the agent's output tool call, its JSON args streamed in pieces."""
    data = json.dumps(reply)
    for i in range(0, len(data), CHUNK):
        if i:
            await asyncio.sleep(PAUSE_S)
        yield {0: DeltaToolCall(name=info.output_tools[0].name if i == 0 else None, json_args=data[i:i + CHUNK])}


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


async def _script(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[DeltaToolCalls]:
    """The main scenario, "Where is my parcel and why is it late?": the parcels in the air, then each one's tracking
    (parallel calls in one request), then the reply built from the results. Never reads the question itself."""
    results = {p.tool_name: p.content for p in messages[-1].parts if isinstance(p, ToolReturnPart)}
    tracks = [p.content for p in messages[-1].parts
              if isinstance(p, ToolReturnPart) and p.tool_name == "get_order_tracking"]
    if not results:
        yield {0: DeltaToolCall("list_orders", json.dumps({"status": "in_progress"}), tool_call_id="list")}
    elif tracks:
        async for chunk in reply_chunks(info, _reply(tracks)):
            yield chunk
    elif flying := results["list_orders"]["orders"]:
        yield {i: DeltaToolCall("get_order_tracking", json.dumps({"order": o["trackingNumber"]}), tool_call_id=f"t{i}")
               for i, o in enumerate(flying)}
    else:
        async for chunk in reply_chunks(info, {"answer": "You have no parcels in the air right now.",
                                               "intent": "where"}):
            yield chunk


def scripted_model() -> FunctionModel:
    return FunctionModel(stream_function=_script, model_name="test")
