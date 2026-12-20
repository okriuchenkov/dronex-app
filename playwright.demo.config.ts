import { randomUUID } from 'node:crypto';
import { defineConfig } from '@playwright/test';

// The demo video's own run (tests/demo/record.ts): its own ports (not the e2e's 3100-5999, not the owner's 3000/8000) and its own
// database dronex_demo_<h>. `npm run demo:record`; DEMO_MODEL=test is the dry run with the scripted model (no Gemini call).
// The API reads its settings from the backend env file as usual (app/envfile.py), so GEMINI_API_KEY stays;
// NEXT_PUBLIC_MAPBOX_TOKEN comes from the .env.local of the checkout that runs this.
const port = Number(process.env.PW_DEMO_PORT) || 3050;
const apiPort = port + 1000;
const url = `http://localhost:${port}`;
const apiUrl = `http://localhost:${apiPort}`;
process.env.PW_DEMO_URL = url;
process.env.PW_PROXY_SECRET ||= randomUUID();
const proxySecret = process.env.PW_PROXY_SECRET;
const real = process.env.DEMO_MODEL !== 'test';
const db = { E2E_DB_PREFIX: 'dronex_demo', DEMO_PASSWORD: 'demo-pass-video' };
const dbCmd = (what: string) => `uv run --quiet --directory backend python ../tests/e2e/e2e_db.py ${what}`;

export default defineConfig({
  testDir: './tests/demo',
  testMatch: 'record.ts',
  workers: 1,
  timeout: 600_000,
  globalTeardown: './tests/demo/teardown.ts',
  use: {
    baseURL: url,
    // iPhone 16 screen (devices.css has the 14 Pro frame, the same size): recorded as is, compose.mjs puts it in the frame.
    viewport: { width: 390, height: 830 },
    video: { mode: 'on', size: { width: 390, height: 830 } },
    colorScheme: 'dark',
    hasTouch: true,
  },
  webServer: [
    {
      // The rules index (embeddings: real Gemini calls) is built only for a real take; the scripted model's rules scene shows what it gets.
      command: `${dbCmd('setup')} && export DATABASE_URL="$(${dbCmd('url')})" && ${real ? 'uv run --quiet --directory backend python -m app.rules && ' : ''}uv run --quiet --directory backend uvicorn app.main:app --port ${apiPort} --no-proxy-headers --timeout-keep-alive 65`,
      url: `${apiUrl}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...db,
        // Real flight speed: the seeded parcel in the air already met a headwind, and the second order waits for a drone for minutes.
        FLIGHT_SCALE: '1',
        APP_URL: url,
        ALLOWED_ORIGINS: url,
        PROXY_SECRET: proxySecret,
        PUBLIC_WS_URL: `ws://localhost:${apiPort}/ws`,
        RATE_LIMIT_IP_FACTOR: '1000',
        RESEND_API_KEY: '', // no real mail
        MONO_TOKEN: '', // payment by the saved demo card, never the real mono
        LANGFUSE_PUBLIC_KEY: '', // no traces of the takes
        LANGFUSE_SECRET_KEY: '',
        // The scripted model for a dry run; without DEMO_MODEL the real one, with GEMINI_API_KEY from the backend env file.
        ...(!real ? { ASSISTANT_MODEL: 'test', GEMINI_API_KEY: '' } : {}),
      },
    },
    {
      command: `npm run build && npm run start -- --port ${port}`,
      url,
      reuseExistingServer: false,
      timeout: 240_000,
      // NEXT_PUBLIC_MAPBOX_TOKEN is not set here: Next takes it from .env.local.
      env: { API_URL: apiUrl, PROXY_SECRET: proxySecret },
    },
  ],
});
