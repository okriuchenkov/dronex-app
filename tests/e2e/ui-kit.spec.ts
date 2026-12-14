import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('UI kit showcase', async ({ page }) => {
  await page.goto('/design-system');
  await expect(page.getByRole('button', { name: 'Pay $24.84' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Disabled' })).toBeDisabled();
  await expect(page.getByPlaceholder('Enter CVV')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Nothing found')).toBeVisible();

  const opener = page.getByRole('button', { name: 'Open sheet' });
  await opener.click();
  await expect(page.getByRole('dialog')).toBeVisible();
  for (let i = 0; i < 3; i++) await page.keyboard.press('Tab');
  expect(await page.evaluate(() => (a => a === document.body || !!a?.closest('dialog'))(document.activeElement))).toBe(true); // focus never lands on the inert page
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(opener).toBeFocused();

  await page.getByRole('switch', { name: 'Dark theme' }).check();
  await shot(page, 'ui-kit');
});
