"""The evaluation runner (evals/): the offline cases pass on the scripted model, and a deliberately wrong answer fails
the check that should catch it (an evaluation that always passes is worthless)."""
import json

import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from app import assistant_fake
from evals import cases as cases_module
from evals.cases import CASES, LIVE, Case
from evals.run import grounded, language, passed, run

OFFLINE = [c for c in CASES if c.offline]
WHERE = Case("where", "en", "Where is my parcel?", ("list_orders",), order="windy", button=LIVE)


@pytest.fixture(autouse=True)
def _no_pauses(monkeypatch):
    monkeypatch.setattr(assistant_fake, "PAUSE_S", 0)


def wrong_model(answer=None, order=None):
    """list_orders, then a reply about the order with the given tracking prefix (default: the delayed FG one)."""
    async def stream(messages, info):
        returns = [p for p in messages[-1].parts if isinstance(p, ToolReturnPart)]
        if not returns:
            yield {0: DeltaToolCall("list_orders", json.dumps({"status": "in_progress"}), tool_call_id="l")}
            return
        listed = returns[0].content["orders"]
        shown = next(o for o in listed if o["trackingNumber"].startswith(order or "FG"))
        reply = {"answer": answer or f"{shown['trackingNumber']} arrives at {shown['eta']['time']}.",
                 "intent": "where", "order_id": shown["id"], "button": "live_map"}
        async for chunk in assistant_fake.reply_chunks(reply):
            yield chunk
    return FunctionModel(stream_function=stream, model_name="wrong")


def checks_of(report):
    (case,) = report.cases
    return {k: a.value for k, a in case.assertions.items()}


async def test_offline_cases_pass():
    assert len(OFFLINE) == 3
    report, runner = await run(OFFLINE, pause=0)
    assert not report.failures
    assert all(passed(c) for c in report.cases), [(c.name, c.assertions) for c in report.cases if not passed(c)]
    assert runner.requests > 0


async def test_two_runs_give_the_same_result():
    def result(report):  # tracking numbers are random per account: compare the checks and the number of requests
        return [(c.name, {k: a.value for k, a in c.assertions.items()}, c.output.tools, c.output.requests)
                for c in report.cases]
    first, _ = await run(OFFLINE, pause=0)
    second, _ = await run(OFFLINE, pause=0)
    assert result(first) == result(second)


async def test_honest_answer_passes():
    report, _ = await run([WHERE], model=wrong_model(), pause=0)
    assert all(checks_of(report).values())


async def test_invented_time_fails():
    report, _ = await run([WHERE], model=wrong_model(answer="Your parcel arrives at 11:11 PM."), pause=0)
    assert {k for k, v in checks_of(report).items() if not v} == {"grounded"}


async def test_wrong_order_fails():
    report, _ = await run([WHERE], model=wrong_model(order="GF"), pause=0)  # the calm parcel, not the delayed one
    assert {k for k, v in checks_of(report).items() if not v} == {"order"}


def test_checks_helpers():
    results = json.dumps([[{"eta": {"time": "4:57 PM"}, "amount": 7.5, "trackingNumber": "FG345633445PN"}]])
    assert grounded("FG345633445PN arrives at 4:57\u202fPM, $7.50 refunded.", results)
    assert not grounded("It arrives at 4:58 PM.", results)
    assert not grounded("You get $9.99 back.", results)
    assert not grounded("Order FG111111111PN is late.", results)
    assert [language(t) for t in ("Hello", "Привет, заказ в пути", "Привіт, замовлення в дорозі")] == ["en", "ru", "uk"]


def test_cases_are_well_formed():
    assert len({c.name for c in CASES}) == len(CASES) and 30 <= len(CASES) <= 40
    assert {c.lang for c in CASES} == {"en", "ru", "uk"} and all(c.lang == c.name[:2] for c in CASES)
    assert cases_module.CASES is CASES
