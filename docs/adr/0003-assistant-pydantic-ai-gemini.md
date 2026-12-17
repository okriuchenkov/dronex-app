# ADR 0003: the assistant on pydantic-ai and Gemini Flash-Lite (free tier), demo accounts only

Date: 2026-12-17. Status: accepted.

## Context

M5 adds the first AI feature: a chat that answers questions about the user's own deliveries ("Where is my parcel and
why is it late?"). The answer must come from the backend's facts (flight state, ETA, payments), not from the model's
guess, and the model must never reach other users' data. Constraints: no money for the model, the key stays on the
server (ADR 0002: the browser talks only to `/api/*`), and tests never call the provider.

## Decision

- **Library: pydantic-ai** in FastAPI (`backend/app/assistant.py`). It gives typed tools, `deps` the model never sees
  (the session's user id, the DB session, "now", the time zone), structured output, streamed events, and test models
  (`FunctionModel`, our scripted `app/assistant_fake.py`). The provider changes with one model string.
- **Model: Gemini Flash-Lite on the Gemini API free tier** (`ASSISTANT_MODEL=google:gemini-3.5-flash-lite`,
  `GEMINI_API_KEY`). The quota is 15 requests a minute and 500 a day. The service caps itself at 150 messages a day, and
  each message takes 2–4 model requests.
- **Demo accounts only in production** (`ASSISTANT_DEMO_ONLY=true`). Google may use free-tier input to improve its
  products, so only generated demo data goes to it. Real accounts see "The assistant is available in the demo".
- **Read-only.** Five tools read orders, tracking, payments, promos and the cancellation window. Nothing changes state;
  actions (address change, tickets) with a human's confirmation are M6.
- **Output: `NativeOutput(Reply)`.** Gemini answers with JSON by the `Reply` schema, with `answer` first. The server
  streams `answer` out of the partial JSON, so the text arrives in pieces. A button is shown only for an order that a tool
  returned in this turn (`checked_button`).
- **Transport: SSE over `POST`** through the existing Next proxy, not the M4 WebSocket. The WebSocket goes to Render
  directly with a ticket, drops when Render sleeps and carries only server pushes.
- **Failures.** Google's `503` before any text gets up to 2 retries. Errors map to codes the chat shows
  (`assistant_resting`, `assistant_rate_limited`, `assistant_overloaded`, `assistant_timeout`, `assistant_failed`). A turn
  that showed nothing is forgiven by the limits and not stored.

## Rejected options

- **The `google-genai` SDK with our own tool loop**: the loop would be visible in our code, but we would write streaming,
  tool schemas and a fake model ourselves, and a provider change would rewrite the module. The agent loop is shown from
  the inside in M6 (LangGraph).
- **The Vercel AI SDK in Next.js**: a ready chat UI, but the logic and the key would move to TypeScript on Vercel, and
  the tools would call our API over HTTP. This breaks ADR 0002.
- **A paid model (OpenAI, Anthropic, paid Gemini)**: better quality and no free-tier terms, but it costs money for a
  portfolio demo. One model string switches to it later.
- **Tool output mode** (the answer as a final tool call): with it Gemini returned the whole answer as one piece, so
  nothing streamed. `NativeOutput` replaced it in #178.

## Consequences

- With a schema answer and tools together Gemini runs in the `VALIDATED` function-calling mode, where the model may
  answer without calling a tool. The guards are the system prompt and `checked_button`. An eval over the stored
  conversations is M7: every turn stores its full pydantic-ai message list.
- 15 requests a minute for the whole service: several visitors at once will see "Too many questions right now".
- The free tier must not serve visitors from the EEA, Switzerland and the UK under Google's terms. The owner accepted
  this for the demo; the fix is a paid key or another provider.
- `tzdata` is a runtime dependency: Debian slim has no legacy zone names such as `Europe/Kiev`, which Chrome sends.
- Results of the real-model check — [`docs/handover/m5.md`](../handover/m5.md), section 5.
