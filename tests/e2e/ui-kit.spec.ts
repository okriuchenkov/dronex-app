import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('UI kit showcase', async ({ page }) => {
  await page.goto('/design-system');
  await expect(page.getByRole('button', { name: 'Pay $24.84' })).toBeVisible();
  const disabled = page.getByRole('button', { name: 'Disabled' });
  await expect(disabled).toBeDisabled();
  await expect(disabled).not.toHaveCSS('background-color', 'rgb(125, 18, 19)'); // grey (surface), not dark red
  await expect(disabled).not.toHaveCSS('color', 'rgb(255, 255, 255)');
  await expect(page.getByPlaceholder('Enter CVV')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Nothing found')).toBeVisible();

  const opener = page.getByRole('button', { name: 'Open sheet' });
  await opener.click();
  await expect(page.getByRole('dialog')).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflow)).toBe('hidden'); // page does not scroll under the sheet
  for (let i = 0; i < 3; i++) await page.keyboard.press('Tab');
  expect(await page.evaluate(() => (a => a === document.body || !!a?.closest('dialog'))(document.activeElement))).toBe(true); // focus never lands on the inert page
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(opener).toBeFocused();

  await page.getByRole('switch', { name: 'Dark theme' }).check();
  await shot(page, 'ui-kit');
});
