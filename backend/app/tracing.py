"""Langfuse tracing of the assistant (M7): pydantic-ai's own OpenTelemetry spans (model requests, tools, tokens),
sent over OTLP/HTTP to ${LANGFUSE_HOST}/api/public/otel in the background. Off without both keys: then nothing here
imports the SDK or the exporter and nothing is sent.
Only demo accounts are traced: a trace starts only at a span that carries a user (`stream`, `action`, demo accounts
only), so a model run with no such span above it (a registered user's turn) is dropped by the sampler. The user is a
hash of the id; the e-mail, the cookie and the keys are never put on a span (docs/security/threat-model.md)."""
import base64
import hashlib
import logging
import os
import threading
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing

from opentelemetry import trace  # the API only: pydantic-ai imports it anyway

from app.settings import settings

log = logging.getLogger(__name__)
TIMEOUT_S = 3.0  # per export, retries included; a slow Langfuse holds the export thread only, never the chat
SHUTDOWN_S = 5.0  # the last flush at API stop, well inside Render's stop window (the SDK's own bound is 30 s)
HOST = "https://cloud.langfuse.com"  # the EU region
_provider = None  # the SDK's TracerProvider while tracing is on


def user_hash(user_id: uuid.UUID) -> str:
    return hashlib.sha256(str(user_id).encode()).hexdigest()[:16]


def setup() -> None:
    """At API start (main.lifespan). Without both keys: nothing."""
    global _provider
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExportResult
    from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, Decision, ParentBased, Sampler, SamplingResult
    from pydantic_ai import Agent
    from pydantic_ai.models.instrumented import InstrumentationSettings

    class Users(Sampler):  # a trace starts only at a span that carries a (demo) user
        def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None, links=None,
                          trace_state=None):
            return SamplingResult(Decision.RECORD_AND_SAMPLE if attributes and "user.id" in attributes
                                  else Decision.DROP)

        def get_description(self):
            return "Users"

    class Exporter(OTLPSpanExporter):
        failing = False

        def export(self, spans):
            result = super().export(spans)
            failed = result is not SpanExportResult.SUCCESS
            if failed and not self.failing:  # once per outage, and never the keys
                log.warning("Langfuse export failed: traces are dropped until it answers")
            self.failing = failed
            return result

    # The exporter's own lines may quote Langfuse's response, and repeat on every batch: ours above replaces them.
    logging.getLogger("opentelemetry.exporter").setLevel(logging.CRITICAL + 1)
    auth = base64.b64encode(f"{settings.langfuse_public_key}:{settings.langfuse_secret_key}".encode()).decode()
    endpoint = f"{(settings.langfuse_host or HOST).rstrip('/')}/api/public/otel/v1/traces"
    # A remote parent (a client's `traceparent`) never turns tracing on.
    env = "production" if os.environ.get("RENDER") else "development"  # Render sets RENDER; Langfuse reads this as its environment
    _provider = TracerProvider(resource=Resource.create({"service.name": "dronex-api", "deployment.environment": env}),
                               sampler=ParentBased(Users(), remote_parent_sampled=ALWAYS_OFF,
                                                   remote_parent_not_sampled=ALWAYS_OFF))
    _provider.add_span_processor(BatchSpanProcessor(
        Exporter(endpoint=endpoint, headers={"Authorization": f"Basic {auth}"}, timeout=TIMEOUT_S)))
    Agent.instrument_all(InstrumentationSettings(tracer_provider=_provider))


def shutdown() -> None:
    """At API stop: send what is queued (Render stops an idle free instance), then tracing is off."""
    global _provider
    if _provider:
        from pydantic_ai import Agent
        Agent.instrument_all(False)
        # The SDK's shutdown takes no timeout (its own bound is 30 s): wait SHUTDOWN_S at most. Both threads are
        # daemons, so an unfinished export never holds the process.
        stop = threading.Thread(target=_provider.shutdown, daemon=True)
        stop.start()
        stop.join(SHUTDOWN_S)
        _provider = None


def _traced(user) -> bool:
    return _provider is not None and user.is_demo


async def _turn(events: AsyncIterator[str], user) -> AsyncIterator[str]:
    attrs = {"user.id": user_hash(user.id), "model": settings.assistant_model}
    with _provider.get_tracer("dronex").start_as_current_span("chat turn", attributes=attrs):
        async with aclosing(events):
            async for e in events:
                yield e


def stream(events: AsyncIterator[str], user) -> AsyncIterator[str]:
    """A chat turn's stream inside its root span (demo accounts, tracing on); otherwise the stream as it is."""
    return _turn(events, user) if _traced(user) else events


def note(**attrs) -> None:
    """Attributes of the current turn (intent, error code); nothing when it is not traced. `_` becomes `.`, so
    `langfuse_trace_input` sets Langfuse's trace input."""
    trace.get_current_span().set_attributes({k.replace("_", "."): v for k, v in attrs.items()})


def action(user, kind: str, status: str, started_ns: int) -> None:
    """A confirmed card (its button) as its own trace: kind, status, and the time from the press to the result."""
    if _traced(user):
        _provider.get_tracer("dronex").start_span(
            "assistant action", start_time=started_ns,
            attributes={"user.id": user_hash(user.id), "kind": kind, "status": status}).end()

