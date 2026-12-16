# Роадмап Dronex

Dronex — портфолио-проект под вакансии AI Full-Stack / AI Product / AI Agent Engineer / LLM Application Developer.
Цель — не очередной чат-бот, а рабочая платформа доставки посылок дронами: мобильный интерфейс, Python-бэкенд,
интеграции, AI-ассистент и AI-агент с подтверждением действий человеком. Стек осваивается по мере реализации,
по одной вехе. Существующий дизайн из Figma — основа, без нужды не переделывается.

Итог для работодателя: репозиторий с понятной структурой, README с архитектурой и диаграммой
(Frontend ↔ Backend ↔ DB ↔ LLM), живое демо по ссылке, короткое видео, примеры AI-запросов и вызовов инструментов,
тесты бэкенда и AI, описание ошибок, ограничений и безопасности. В резюме — только реализованное и протестированное.

## Вехи

| Веха | Что | Ключевые технологии |
|---|---|---|
| **M1** ✅ | Весь интерфейс из Figma, кликабельный, обе темы, моки в форме будущего API ([спецификация](2026-12-14-m1-figma-ui-design.md)) | Next 16, CSS Modules, Mapbox, Playwright |
| **M2** ✅ | Python-бэкенд: пользователи, магазины, заказы, статусы. Фронтенд на настоящих данных. Каталог и оформление заказа (новые экраны — design-agent) | FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Alembic, pytest, Docker ([ADR 0002](../adr/0002-backend-fastapi-same-origin.md), [handover](../handover/m2.md)) |
| **M2b** ✅ | Аккаунт: сброс пароля по письму (Mailpit локально, Resend в реальной работе), чистка истёкших сессий, смена e-mail с паролем ([спецификация](2026-12-15-m2b-account-design.md), [план](../plans/2026-12-15-m2b-account.md), [handover](../handover/m2b.md)) | smtplib, Mailpit, Resend |
| **M3** ✅ | Безопасность: модель угроз, лимиты попыток, строгая CSP и заголовки, границы API, токен сброса вне журналов ([спецификация](2026-12-15-m3-security-design.md), [план](../plans/2026-12-15-m3-security.md), [handover](../handover/m3.md), [модель угроз](../security/threat-model.md)) | PostgreSQL advisory locks, Next proxy (CSP nonce) |
| **M3b** ✅ | Деплой: Vercel + бесплатный хостинг для FastAPI и PostgreSQL, живое демо по ссылке ([dronex-app.vercel.app](https://dronex-app.vercel.app)); проверка HTTPS, HSTS, Secure-cookie, IP за прокси и CSP с картой на настоящем адресе (решение владельца 2026-12-15 — раньше M7) ([спецификация](2026-12-15-m3b-deploy-design.md), [план](../plans/2026-12-15-m3b-deploy.md), [handover](../handover/m3b.md), [выкладка](../deploy.md)) | Vercel, Render (Docker), Neon |
| **M4** ✅ | Real-time и интеграции: полёт ведёт сервер (события ветра и задержек, ETA), координаты по WebSocket, автоматические статусы, plata by mono (test mode) + подписанные вебхуки вместо Stripe, история транзакций, возврат ([спецификация](2026-12-16-m4-realtime-payments-design.md), [план](../plans/2026-12-16-m4-realtime-payments.md), [handover](../handover/m4.md)); хвосты — #148 и проверка `X-Forwarded-For` | async Python, WebSockets, plata by mono |
| **M5** | AI Delivery Assistant: чат (экран — design-agent), определение намерения, tool calling к API заказов, structured outputs, streaming. ETA считает бэкенд, не модель | OpenAI / Anthropic API |
| **M6** | RAG по правилам доставки + агент управления заказами (смена адреса, тикеты) с human-in-the-loop, MCP. Агент не управляет полётом и маршрутом | pgvector, embeddings, LangGraph, MCP |
| **M7** | Оценка и эксплуатация: тесты AI-ответов, tool calling и RAG, трассировка, деплой, демо-видео. Опционально — n8n-автоматизации (вебхуки заказов, уведомления в Telegram/e-mail, триаж поддержки) | Promptfoo / DeepEval, Langfuse, n8n |

Безопасность — сквозная тема: базовые правила действуют с M1 (нет секретов в коде, нет хранения номеров карт),
а в M3 она продумывается целиком, до появления денег и AI-агента. Защита от prompt injection и ограничения
инструментов агента — дополнительно в M5–M6.

CI в GitHub Actions не используется (решение владельца 2026-12-15): все проверки запускаются локально перед PR.
