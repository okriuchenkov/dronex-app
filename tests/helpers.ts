import { expect, test, type Page } from '@playwright/test';

// Screenshot to test-results/screens/<name>-<project>.png + no horizontal overflow.
export async function shot(page: Page, name: string): Promise<void> {
  const project = test.info().project.name;
  await page.screenshot({ path: `test-results/screens/${name}-${project}.png`, fullPage: true });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

export async function loginAs(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem('dronex.session', '{"email":"julia_mayer@gmail.com"}'));
}
