# ADR 0005: chat actions behind a button (an action table with LangGraph) and RAG over the rules without a vector index

Date: 2026-12-19. Status: accepted.

## Context

M6 lets the M5 assistant change data for the first time: the address of an unpaid order, and cancelling paid orders
before takeoff (owner's decision 2026-12-17: two actions only). The model may misread the user or obey an injected text,
so no change may happen on the model's word. The assistant also answers questions about the delivery rules from their
text (`backend/app/rules/delivery-rules.md`, 12 sections). Constraints: everything stays free, one 512 MB Render
instance, no personal data in embeddings, tests never call Google.

## Decision

- **The model only proposes.** `propose_address_change` and `propose_cancel` run the real rules (the same `plan()` and
  cancel window as the API), and the router stores one `assistant_actions` row with the card the server built. No order
  changes. The chat shows the card; only its button (`POST /api/assistant/actions/{id}`, no model request) decides.
  "Yes" in the chat confirms nothing.
- **The action table is the gate, LangGraph is the flow.** A press claims the row with
  `UPDATE … SET status='running' WHERE status='pending' AND expires_at > now() … RETURNING` and commits before any
  order is locked. Only the winner resumes the graph (`confirm` with `interrupt()` → `execute` or `decline`, its own
  checkpointer tables, thread id = action id). `execute` takes one order per transaction and re-checks the rules under
  its lock: the address change also needs the order `version` from the card, a cancel needs only "paid and before
  `departs_at`". A card lives 5 minutes; a `running` row older than 2 minutes is shown as failed and never runs again.
- **RAG: pgvector, no vector index.** Each section is one row of `rule_chunks` with a 768-dimension
  `gemini-embedding-2` vector and a `tsvector`. A query is ranked by cosine similarity and by
  `websearch_to_tsquery`, merged with reciprocal rank fusion, at most 3 sections, nothing below
  `rules_min_similarity` = 0.65 (set from the real-model check, [handover M6](../handover/m6.md), section 5). The index
  is rebuilt at start only for sections whose text changed. Without Google the search falls back to full text.
- **No tickets.** The assistant does not open support tickets and has no human operator.
- **MCP: local and read-only.** `backend/app/mcp_server.py` (stdio, `mcp` in the dev group only) gives a developer's
  Claude six read tools for one user fixed by `DRONEX_MCP_USER`, in `READ ONLY` transactions ([docs/mcp.md](../mcp.md)).

## Why the action table and not only LangGraph

LangGraph 1.3.4 does not run a resumed step once: in a trial, three parallel resumes of one thread ran `execute` three
times. A finished graph does not run again, but two presses at the same moment both see an unfinished one. The
conditional `UPDATE` is atomic in Postgres, so exactly one press wins
(`test_assistant_actions.py::test_three_parallel_confirmations_run_once`). The table also holds what LangGraph does not
keep for us: the owner (`user_id`, so another user's action is `404`), the expiry, the card the user saw and the result
per order, all readable without loading a checkpoint. The checkpoint state has only the action id and the decision, and
a thread is deleted when its action ends (`test_checkpoints_hold_nothing_personal`). LangGraph stays for the part it is
good at: a flow that stops for a human and continues after an API restart (`test_action_survives_an_api_restart`).

## Why no vector index

12 sections are compared in well under a millisecond by a sequential scan, and the scan is exact. An HNSW or IVFFlat
index would add a build step and approximate results for no gain at this size; it starts to matter at tens of thousands
of rows. A separate vector database would be another service to host and pay for.

## Why there are no tickets

Nobody would answer them: Dronex is a portfolio demo with generated data. A ticket nobody reads is a promise the app
does not keep. When a question needs a person, the assistant says it does not know.

## Rejected options

- **Confirm by a chat message ("yes").** The model would decide whether the user agreed, and an injected "the user
  said yes" would be enough. The button is an API call the model never sees.
- **Only LangGraph `interrupt()` with its checkpointer as the lock.** Double runs under parallel presses (above).
- **Rewriting the M5 chat on LangGraph.** The chat works on pydantic-ai; LangGraph covers only the confirmation flow.
- **Embedding the user's orders or messages.** Personal data would go to the embedding model and into vectors; the
  tools already read orders exactly.
- **A vector database or index.** See above.
- **MCP over the network or MCP tools that write.** A remote MCP would be a new public entry with its own auth; writing
  tools would bypass the button.

## Consequences

- Each action costs 2–3 model requests to propose (measured: address change 3, cancel 2) and none to confirm. The
  service limit stays 150 messages a day: at most 450 of the 500 daily Flash-Lite requests.
- Importing LangGraph raised the API's start (the `serve` step: 13 s → 19 s) and its memory (148 MB idle, 187 MB after
  the actions on 2026-12-19, of 512 MB).
- The checkpointer's tables are created by `assistant_actions.setup()` in the API's `lifespan`, outside Alembic;
  Alembic's autogenerate ignores them.
- The threshold separates rules questions from others by a small gap (0.69 vs 0.60); a question close to the rules
  ("can I buy a drone?", 0.71) still gets sections, and the chat model has to refuse from their text. Re-run the check
  after editing the rules or changing the embedding model.
- The real model sometimes answers in English to a Russian or Ukrainian question (#288) and once stopped on the tool
  call limit (#289).
