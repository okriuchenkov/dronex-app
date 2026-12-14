import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('UI kit showcase', async ({ page }) => {
  await page.goto('/design-system');
  await expect(page.getByRole('button', { name: 'Pay $24.84' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Disabled' })).toBeDisabled();
  await expect(page.getByPlaceholder('Enter CVV')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Nothing found')).toBeVisible();

  await page.getByRole('button', { name: 'Open sheet' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();

  await page.getByRole('switch', { name: 'Dark theme' }).check();
  await shot(page, 'ui-kit');
});
