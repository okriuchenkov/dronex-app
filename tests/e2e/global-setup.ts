import { execFileSync } from 'node:child_process';

import type { FullConfig } from '@playwright/test';

import { DEMO_PASSWORD } from '../helpers';

// Fresh e2e database for every run: dronex_e2e_<h>, migrations, demo seed (see e2e_db.py).
// The API (webServer) is already up by now; it opens connections per request, so recreating the base under it is safe.
// Pages of the app, dynamic segments filled with any id.
const routes = ['/sign', '/register', '/restore', '/restore/new', '/home', '/order', '/order/x/paid', '/track/x', '/profile', '/profile/cards',
  '/profile/cards/new', '/profile/edit', '/history', '/notifications', '/transactions', '/promo', '/settings', '/language', '/support', '/assistant'];

export default async function globalSetup(config: FullConfig) {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'setup'], {
    stdio: 'inherit',
    env: { ...process.env, DEMO_PASSWORD },
  });
  // `next dev` compiles a page on its first request, which under load takes longer than a test waits (a flaky
  // redirect to /home, a fake clock moved before the page asked for anything). Compile them all before the tests.
  const base = config.projects[0].use.baseURL!;
  await Promise.all(routes.map((r) => fetch(base + r)));
}
