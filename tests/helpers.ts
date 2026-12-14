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

export async function loginAs(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem('dronex.session', '{"email":"julia_mayer@gmail.com"}'));
}
