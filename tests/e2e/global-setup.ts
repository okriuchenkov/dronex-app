import type { FullConfig } from '@playwright/test';

// The fresh e2e database (dronex_e2e_<h>, migrations, demo seed) is made by the API webServer command in playwright.config.ts.
// Pages of the app, dynamic segments filled with any id.
const routes = ['/sign', '/register', '/restore', '/restore/new', '/home', '/order', '/order/x/paid', '/catalog', '/cart', '/checkout', '/track/x', '/profile', '/profile/cards',
  '/profile/cards/new', '/profile/edit', '/history', '/notifications', '/transactions', '/promo', '/settings', '/language', '/support', '/assistant'];

export default async function globalSetup(config: FullConfig) {
  // `next dev` compiles a page on its first request, which under load takes longer than a test waits (a flaky
  // redirect to /home, a fake clock moved before the page asked for anything). Compile them all before the tests.
  const base = config.projects[0].use.baseURL!;
  await Promise.all(routes.map((r) => fetch(base + r)));
}
