import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('theme follows system and persists user choice', { tag: '@screens' }, async ({ page }, info) => {
  await page.goto('/design-system');
  await expect(page.locator('html')).toHaveAttribute('data-theme', info.project.name);
  await shot(page, 'design-system');
  await page.evaluate(() => localStorage.setItem('dronex.theme', 'light'));
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(bg).toBe('rgb(255, 255, 255)');
});
