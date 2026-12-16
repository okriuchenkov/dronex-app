"""The scripted offline model (`ASSISTANT_MODEL=test`): tests and e2e never call Google."""
import asyncio
import json
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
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


async def _script(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[DeltaToolCalls]:
    async for chunk in reply_chunks(info, {"answer": "Hello from the test model.", "intent": "other"}):
        yield chunk


def scripted_model() -> FunctionModel:
    return FunctionModel(stream_function=_script, model_name="test")
