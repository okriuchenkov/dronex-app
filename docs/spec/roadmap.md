# Dronex roadmap

Dronex is a portfolio project aimed at AI Full-Stack / AI Product / AI Agent Engineer / LLM Application Developer roles.
The goal is not yet another chatbot but a working drone parcel delivery platform: a mobile interface, a Python backend,
integrations, an AI assistant and an AI agent whose actions a human confirms. The stack is learned as it is implemented,
one milestone at a time. The existing Figma design is the basis and is not redone without need.

The result for an employer: a repository with a clear structure, a README with the architecture and a diagram
(Frontend ↔ Backend ↔ DB ↔ LLM), a live demo by link, a short video, examples of AI requests and tool calls,
backend and AI tests, a description of errors, limitations and security. The résumé lists only what is implemented and tested.

## Milestones

| Milestone | What | Key technologies |
|---|---|---|
| **M1** ✅ | The whole interface from Figma, clickable, both themes, mocks in the shape of the future API ([spec](2026-12-14-m1-figma-ui-design.md)) | Next 16, CSS Modules, Mapbox, Playwright |
| **M2** ✅ | Python backend: users, stores, orders, statuses. The frontend on real data. Catalog and checkout (new screens — design-agent) | FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Alembic, pytest, Docker ([ADR 0002](../adr/0002-backend-fastapi-same-origin.md), [handover](../handover/m2.md)) |
| **M2b** ✅ | Account: password reset by email (Mailpit locally, Resend in real use), cleanup of expired sessions, email change with a password ([spec](2026-12-15-m2b-account-design.md), [plan](../plans/2026-12-15-m2b-account.md), [handover](../handover/m2b.md)) | smtplib, Mailpit, Resend |
| **M3** ✅ | Security: threat model, attempt limits, strict CSP and headers, API boundaries, reset token kept out of logs ([spec](2026-12-15-m3-security-design.md), [plan](../plans/2026-12-15-m3-security.md), [handover](../handover/m3.md), [threat model](../security/threat-model.md)) | PostgreSQL advisory locks, Next proxy (CSP nonce) |
| **M3b** ✅ | Deployment: Vercel + free hosting for FastAPI and PostgreSQL, a live demo by link ([dronex-app.vercel.app](https://dronex-app.vercel.app)); a check of HTTPS, HSTS, the Secure cookie, the IP behind a proxy and CSP with the map on the real address (owner's decision 2026-12-15 — earlier than M7) ([spec](2026-12-15-m3b-deploy-design.md), [plan](../plans/2026-12-15-m3b-deploy.md), [handover](../handover/m3b.md), [deployment](../deploy.md)) | Vercel, Render (Docker), Neon |
| **M4** ✅ | Real-time and integrations: the server drives the flight (wind and delay events, ETA), coordinates over WebSocket, automatic statuses, plata by mono (test mode) + signed webhooks instead of Stripe, transaction history, refund ([spec](2026-12-16-m4-realtime-payments-design.md), [plan](../plans/2026-12-16-m4-realtime-payments.md), [handover](../handover/m4.md)); leftovers — #148 and the `X-Forwarded-For` check | async Python, WebSockets, plata by mono |
| **M5** ✅ | AI Delivery Assistant: chat (screen — design-agent), intent detection, tool calling to the orders API, structured outputs, streaming. The backend computes the ETA, not the model. Read-only, demo accounts only in production ([spec](2026-12-17-m5-ai-assistant-design.md), [plan](../plans/2026-12-17-m5-ai-assistant.md), [ADR 0003](../adr/0003-assistant-pydantic-ai-gemini.md), [handover](../handover/m5.md)) | pydantic-ai, Gemini Flash-Lite (free tier), SSE |
| **M5b** ✅ | CI on every pull request (GitHub Actions, free for a public repository), mono refunds that the webhook did not bring, one order per checkout (idempotency key), a live map that falls back to polling when the WebSocket is silent ([plan](../plans/2026-12-17-m5b-ci-reliability.md)) | GitHub Actions, Playwright |
| **M5c** ✅ | Delete the account for good, change the address of an unpaid order (the order `version` stops a stale tab from paying an old price) ([plan](../plans/2026-12-17-m5c-account-address.md), [handover](../handover/m5c.md)) | PostgreSQL row locks, Alembic |
| **M5d** ✅ | Drone fleet: a drone and a takeoff time are fixed at payment, waiting for a free drone, a breakdown before takeoff ([plan](../plans/2026-12-17-m5d-drone-fleet.md), [ADR 0004](../adr/0004-drone-fleet-fixed-slots.md), [handover](../handover/m5d.md)) | PostgreSQL row locks |
| **M6** ✅ | RAG over the delivery rules + an order agent in the chat: change the address of an unpaid order, cancel orders before takeoff, each confirmed with a button; MCP server (local, read-only). The agent does not control the flight or the route ([plan](../plans/2026-12-17-m6-order-agent.md), [ADR 0005](../adr/0005-agent-actions-and-rag.md), [handover](../handover/m6.md)) | pgvector, Gemini embeddings, LangGraph, MCP |
| **M6b** ✅ | Catalog, cart and stock: products with variants, a pharmacy chain with its own prices and stock per shop, a cart, goods taken at checkout and held for 15 minutes, two buyers never get the last pack; the assistant searches stock and adds to the cart after a button ([spec](2026-12-19-m6b-catalog-cart-design.md), [plan](../plans/2026-12-19-m6b-catalog-cart.md), [ADR 0006](../adr/0006-stock-computed-from-orders.md), [handover](../handover/m6b.md)) | PostgreSQL row locks, pydantic-ai, LangGraph |
| **M7** ✅ | Evaluation and operations: evals of AI answers and tool calls on the real model (the runner `backend/evals/`, [results](../evals/README.md)), tracing of demo turns in Langfuse, a load test and the connection pool ([results](../perf/README.md)), a demo video script, the final README ([plan](../plans/2026-12-17-m7-quality.md), [handover](../handover/m7.md)) | pydantic-evals, Langfuse (OpenTelemetry), Playwright |

Security is a cross-cutting theme: the basic rules apply from M1 (no secrets in code, no storing of card numbers),
and in M3 it is thought through as a whole, before money and the AI agent appear. Protection against prompt injection and limits
on the agent's tools — additionally in M5–M6.

CI in GitHub Actions runs on every pull request (owner's decision 2026-12-17, replaces the decision of 2026-12-15): checks `backend` and `web`; local checks before a PR stay.
