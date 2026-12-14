import { defineConfig, devices } from '@playwright/test';

// Mobile-only app: every test runs at the design width (375 px).
export default defineConfig({
  testDir: './tests',
  use: {
    ...devices['iPhone 13 Mini'],
    browserName: 'chromium',
    viewport: { width: 375, height: 812 },
    baseURL: 'http://localhost:3100',
  },
  webServer: {
    command: 'npm run dev -- --port 3100',
    url: 'http://localhost:3100',
    reuseExistingServer: !process.env.CI,
  },
});
