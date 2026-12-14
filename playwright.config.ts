import { defineConfig, devices } from '@playwright/test';

// Mobile-only app: browser tests run at the design width (375 px) in both themes.
const mobile = { ...devices['iPhone 13 Mini'], browserName: 'chromium' as const, viewport: { width: 375, height: 812 } };

export default defineConfig({
  use: { baseURL: 'http://localhost:3100' },
  projects: [
    { name: 'dark', testDir: './tests/e2e', use: { ...mobile, colorScheme: 'dark' } },
    { name: 'light', testDir: './tests/e2e', use: { ...mobile, colorScheme: 'light' } },
    { name: 'unit', testDir: './tests/unit' },
  ],
  webServer: {
    command: 'npm run dev -- --port 3100',
    url: 'http://localhost:3100',
    reuseExistingServer: !process.env.CI,
  },
});
