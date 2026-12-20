import { createHash, randomUUID } from 'node:crypto';
import { defineConfig, devices } from '@playwright/test';

import { DEMO_PASSWORD } from './tests/helpers';

// Each checkout (main repo or agent worktree) gets its own ports, so parallel runs never
// reuse another worktree's servers. ponytail: hash collision ~1/900, set PW_PORT if it bites.
// Ports that browsers, fetch and Next refuse ("bad ports" of the Fetch spec) are skipped, for Next and the API (+1000) alike.
const badPorts = [3659, 4045, 4190, 5060, 5061, 6000, 6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080];
let port = Number(process.env.PW_PORT) || 3100 + (createHash('md5').update(process.cwd()).digest().readUInt16BE(0) % 900);
while ([port, port + 1000, port + 2000].some((p) => badPorts.includes(p))) port++;
const apiPort = port + 1000;
const url = `http://localhost:${port}`;
const apiUrl = `http://localhost:${apiPort}`;
// The stand-in for plata by mono's API (tests/e2e/mono_stub.py): the e2e API never talks to the real mono.
const monoPort = port + 2000;
const monoUrl = `http://127.0.0.1:${monoPort}`;
const monoToken = 'e2e-mono-token'; // test-only, the stub accepts nothing else
// Tests that call the API directly (no proxy) read its address from here; workers inherit the env.
process.env.PW_API_URL = apiUrl;
// One random secret per run, for the API and Next alike: every e2e request goes through the proxy's secret check.
process.env.PW_PROXY_SECRET ||= randomUUID();
const proxySecret = process.env.PW_PROXY_SECRET;

// Mobile-only app: browser tests run at the design width (375 px), in the dark theme; the ones with screenshots in the light one too.
const mobile = { ...devices['iPhone 13 Mini'], browserName: 'chromium' as const, viewport: { width: 375, height: 812 } };

export default defineConfig({
  use: { baseURL: url },
  // Demo sign-ins are attempts in flight (e-mail + IP limit: 5) until Argon2 says yes: at most 4 at once, so never a 429.
  workers: 4,
  globalSetup: './tests/e2e/global-setup.ts',
  globalTeardown: './tests/e2e/global-teardown.ts',
  projects: [
    { name: 'dark', testDir: './tests/e2e', grepInvert: /@demo-writes/, use: { ...mobile, colorScheme: 'dark' } },
    // Logic does not depend on the theme: the light theme runs only the tests that take screenshots (shot() in tests/helpers.ts checks the tag).
    { name: 'light', testDir: './tests/e2e', grep: /@screens/, grepInvert: /@demo-writes/, use: { ...mobile, colorScheme: 'light' } },
    { name: 'unit', testDir: './tests/unit' },
    // Tests that change the shared demo account (e.g. pay its order): once, after every test that reads it.
    { name: 'demo-writes', testDir: './tests/e2e', grep: /@demo-writes/, dependencies: ['dark', 'light'], use: { ...mobile, colorScheme: 'dark' } },
  ],
  webServer: [
    {
      // Own API on the e2e database (its URL is built by e2e_db.py from the backend settings and never printed).
      // The database is created and migrated first (e2e_db.py setup), so the API never starts on a missing base, and
      // nothing drops it under a running API (the API uses NullPool: a forced drop breaks a request in flight, and requests fail while the base is missing).
      command: `uv run --quiet --directory backend python ../tests/e2e/e2e_db.py setup && DATABASE_URL="$(uv run --quiet --directory backend python ../tests/e2e/e2e_db.py url)" uv run --quiet --directory backend uvicorn app.main:app --port ${apiPort} --no-proxy-headers --timeout-keep-alive 65`,
      url: `${apiUrl}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      // Test-only values, not secrets: flights take seconds, the demo password is known to tests/helpers.ts.
      // Mail goes to Mailpit (nothing is sent in this task's tests), never to a real provider.
      env: {
        FLIGHT_SCALE: '0.002',
        // A big shared fleet: parallel tests never wait for each other's drone.
        FLEET_SIZE: '50',
        DEMO_PASSWORD,
        SMTP_HOST: 'localhost',
        SMTP_PORT: '1025',
        SMTP_USER: '',
        SMTP_PASSWORD: '',
        SMTP_STARTTLS: 'false',
        // A RESEND_API_KEY from backend/.env would send real mail past Mailpit.
        RESEND_API_KEY: '',
        APP_URL: url,
        // Every test comes from one IP (through Next): per-IP attempt limits ×1000, per-account limits stay real.
        RATE_LIMIT_IP_FACTOR: '1000',
        // An ALLOWED_ORIGINS from backend/.env would not list this port: every POST would get 403.
        ALLOWED_ORIGINS: url,
        PROXY_SECRET: proxySecret,
        // /ws as the browser reaches it: straight to this API (the default points at :8000)
        PUBLIC_WS_URL: `ws://localhost:${apiPort}/ws`,
        // A MONO_TOKEN from backend/.env would reach the real mono: the stub instead.
        MONO_TOKEN: monoToken,
        MONO_API_URL: monoUrl,
        // The scripted offline model (no key, no Google): the main scenario for a "Try demo" user.
        ASSISTANT_MODEL: 'test',
        GEMINI_API_KEY: '',
      },
    },
    {
      command: 'uv run --quiet --directory backend python ../tests/e2e/mono_stub.py',
      url: `${monoUrl}/health`,
      reuseExistingServer: !process.env.CI,
      env: { MONO_STUB_PORT: String(monoPort), MONO_TOKEN: monoToken },
    },
    {
      // The built app, as in production: no per-route compile and no doubled dev effects. PW_DEV=1 runs `next dev` instead (debugging).
      // CI builds in its own step (ci.yml), so it only starts the server here.
      command: process.env.PW_DEV ? `npm run dev -- --port ${port}` : `${process.env.CI ? '' : 'npm run build && '}npm run start -- --port ${port}`,
      url,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
      // No Mapbox token so tests never touch the network.
      env: { API_URL: apiUrl, PROXY_SECRET: proxySecret, NEXT_PUBLIC_MAPBOX_TOKEN: '' },
    },
  ],
});
