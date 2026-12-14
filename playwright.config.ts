import { createHash } from 'node:crypto';
import { defineConfig, devices } from '@playwright/test';

// Each checkout (main repo or agent worktree) gets its own port, so parallel runs never
// reuse another worktree's dev server. ponytail: hash collision ~1/900, set PW_PORT if it bites.
const port = Number(process.env.PW_PORT) || 3100 + (createHash('md5').update(process.cwd()).digest().readUInt16BE(0) % 900);
const url = `http://localhost:${port}`;

// Mobile-only app: browser tests run at the design width (375 px) in both themes.
const mobile = { ...devices['iPhone 13 Mini'], browserName: 'chromium' as const, viewport: { width: 375, height: 812 } };

export default defineConfig({
  use: { baseURL: url },
  projects: [
    { name: 'dark', testDir: './tests/e2e', use: { ...mobile, colorScheme: 'dark' } },
    { name: 'light', testDir: './tests/e2e', use: { ...mobile, colorScheme: 'light' } },
    { name: 'unit', testDir: './tests/unit' },
  ],
  webServer: {
    command: `npm run dev -- --port ${port}`,
    url,
    reuseExistingServer: !process.env.CI,
    // Short simulated flight; no Mapbox token so tests never touch the network.
    env: { NEXT_PUBLIC_TRACKING_DURATION_MS: '4000', NEXT_PUBLIC_MAPBOX_TOKEN: '' },
  },
});
