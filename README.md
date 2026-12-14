# Dronex

Мобильное веб-приложение для отслеживания доставки посылок дронами. Контекст и правила — `CLAUDE.md`.

```bash
npm ci
npx playwright install chromium   # один раз, для e2e
npm run dev                       # http://localhost:3000
npm run lint && npm run build && npm run test:e2e
```
