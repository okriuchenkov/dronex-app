import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('Try demo opens home with demo data', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/sign');
  await shot(page, 'sign-in-try-demo');
  await page.getByRole('button', { name: 'Try demo' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByRole('article').first()).toBeVisible();
  await page.goto('/profile');
  await expect(page.getByText('Julia Mayer').first()).toBeVisible();
});

test('Try demo limit shows the error', { tag: '@screens' }, async ({ page }) => {
  await page.route('**/api/auth/demo', (r) =>
    r.fulfill({ status: 429, headers: { 'Retry-After': '600' }, json: { message: 'Too many attempts. Try again in 10 minutes.' } }));
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).click();
  await expect(page.locator('form').getByRole('alert')).toHaveText('Too many attempts. Try again in 10 minutes.');
  await expect(page).toHaveURL('/sign');
  const alertY = (await page.locator('form').getByRole('alert').boundingBox())!.y;
  expect(alertY).toBeLessThan((await page.getByText('By continuing, I agree to').boundingBox())!.y); // right under the hint
  await shot(page, 'sign-in-demo-limit');
});
