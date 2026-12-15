import { expect, test, type Page } from '@playwright/test';

// Screenshot (after icons and images load, animations stopped: spinners in the start frame) to test-results/screens/<name>-<project>.png + no horizontal overflow.
export async function shot(page: Page, name: string): Promise<void> {
  const project = test.info().project.name;
  // Icons are CSS mask-image SVGs and <img>s load lazily: wait until every one is decoded, or the shot races them.
  // No rAF/timers here: some tests run with page.clock paused.
  await page.evaluate(async () => {
    const urls = new Set<string>();
    for (const el of document.querySelectorAll('*')) {
      const url = /url\("?(.+?)"?\)/.exec(getComputedStyle(el).maskImage)?.[1];
      if (url) urls.add(url);
    }
    for (const img of document.images) urls.add(img.currentSrc || img.src);
    // Fresh Image objects share the browser cache; the page DOM stays untouched (no hydration mismatch).
    await Promise.all([...urls].map((src) => Object.assign(new Image(), { src }).decode().catch(() => {})));
  });
  await page.screenshot({ path: `test-results/screens/${name}-${project}.png`, fullPage: true, animations: 'disabled' });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

// Test-only demo password: the e2e API seeds the demo with it (playwright.config.ts). Not a secret.
export const DEMO_PASSWORD = 'demo-pass-e2e';
export const DEMO_EMAIL = 'julia_mayer@gmail.com';

// Real sign-in through the API in the page's context: the HttpOnly session cookie lands in the browser.
export async function loginAs(page: Page): Promise<void> {
  const r = await page.request.post('/api/auth/login', { data: { email: DEMO_EMAIL, password: DEMO_PASSWORD } });
  expect(r.status()).toBe(200);
}

// A fresh user with a random e-mail (signed in): its home has no orders.
export async function signUp(page: Page): Promise<{ email: string; password: string }> {
  const user = { email: `e2e-${crypto.randomUUID()}@example.com`, password: 'e2e-password' };
  const r = await page.request.post('/api/auth/register', { data: { name: 'E2E User', ...user } });
  expect(r.status()).toBe(201);
  return user;
}
