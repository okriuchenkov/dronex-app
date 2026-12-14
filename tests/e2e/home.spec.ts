import { expect, test, type Page } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test.beforeEach(async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
});

const section = (page: Page, name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

test('three sections, search trims and ignores case, empty result, clear', async ({ page }) => {
  for (const name of ['Expecting payment', 'Current activity', 'Tracking history']) await expect(section(page, name)).toBeVisible();
  await expect(page.getByText('American Eagle')).toBeVisible();
  await shot(page, 'home');

  const search = page.getByPlaceholder('Enter your tracking number');
  await search.fill(' fg3456 ');
  await expect(page.getByText('FG345633445PN')).toBeVisible();
  await expect(page.getByRole('article')).toHaveCount(1);

  await search.fill('zzz');
  await expect(page.getByText('Nothing found')).toBeVisible();
  await expect(page.getByRole('article')).toHaveCount(0);

  await search.fill('');
  await expect(page.getByRole('article')).toHaveCount(6);
});

test('track and show all links', async ({ page }) => {
  await expect(section(page, 'Tracking history').getByRole('link', { name: 'Show all' })).toHaveAttribute('href', '/history');
  await page.getByRole('button', { name: 'Track FG345633445PN' }).click();
  await expect(page).toHaveURL('/track/order-2');
});

test('payment: totals, CVV error at the field, double click pays once', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText('Credit card: **** **** **** 0055')).toBeVisible();
  await expect(sheet.getByText('Amount:')).toBeVisible();
  await expect(sheet.getByText('$22', { exact: true })).toBeVisible();
  await expect(sheet.getByText('$2.84')).toBeVisible();
  const pay = sheet.getByRole('button', { name: 'Pay $24.84' });
  await expect(pay).toBeVisible();
  await shot(page, 'payment');

  const cvv = sheet.getByPlaceholder('Enter CVV');
  await cvv.fill('12');
  await pay.click();
  await expect(sheet.getByText('CVV must be 3 or 4 digits')).toBeVisible();
  await expect(cvv).toHaveAttribute('aria-invalid', 'true');

  await cvv.fill('123');
  await pay.dblclick();
  await expect(sheet).toBeHidden();
  await expect(section(page, 'Current activity').getByText('American Eagle')).toBeVisible();
  await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
  await expect(page.getByText('already been paid')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('payment is locked while the request runs: button disabled, sheet stays open', async ({ page }) => {
  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await page.clock.install();
  await sheet.getByRole('button', { name: 'Pay $24.84' }).click();
  await expect(sheet.locator('button[type=submit]')).toBeDisabled();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeVisible();
  await page.clock.runFor(1000);
  await expect(sheet).toBeHidden();
});

test('pay stays locked while the list reloads after a payment', async ({ page }) => {
  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await page.clock.install();
  await sheet.getByRole('button', { name: 'Pay $24.84' }).click();
  await page.clock.runFor(200); // payment answered, the list refetch is still pending
  await expect(sheet).toBeHidden();
  await expect(page.getByRole('button', { name: 'Pay FD554385773PW' })).toBeDisabled();
  await page.clock.runFor(1000);
  await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
});
