import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test.beforeEach(async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
});

test('tab bar leads to promos; Amazon opens payment with the discount from quote; pays once', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await page.getByRole('link', { name: 'Promo' }).click();
  await expect(page).toHaveURL('/promo');
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Promo' })).toHaveAttribute('aria-current', 'page');

  const promos = page.getByRole('listitem');
  await expect(promos).toHaveCount(3);
  for (const [i, [shop, title]] of [['Amazon', '-20% on delivery'], ['DXL', '-5% on delivery'], ['Samsung', '-20% on delivery']].entries()) {
    await expect(promos.nth(i)).toContainText(shop);
    await expect(promos.nth(i)).toContainText(title);
    await expect(promos.nth(i)).toContainText('06/06/2023 - 06/06/2023');
  }
  // every promo logo actually loads
  for (const img of await page.locator('main img').all()) expect(await img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  await shot(page, 'promo');

  await page.getByRole('button', { name: /Amazon/ }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText('Credit card: **** **** **** 0055')).toBeVisible();
  await expect(sheet.getByText('Amazon -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('$22', { exact: true })).toBeVisible();
  await expect(sheet.getByText('−$4.40')).toBeVisible();
  await expect(sheet.getByText('$2.84')).toBeVisible();
  const pay = sheet.getByRole('button', { name: 'Pay $20.44' });
  await expect(pay).toBeVisible();
  await shot(page, 'promo-payment');

  const cvv = sheet.getByPlaceholder('Enter CVV');
  await cvv.fill('123');
  await pay.dblclick();
  await expect(sheet).toBeHidden();
  await expect(page.getByText('already been paid')).toHaveCount(0);
  expect(page.url()).not.toContain('123');

  // the only awaiting order is paid now
  await page.getByRole('button', { name: /DXL/ }).click();
  await expect(page.getByText('No orders awaiting payment')).toBeVisible();
  await expect(sheet).toBeHidden();
  expect(errors).toEqual([]);
});

test('Promocode in the home payment sheet leads to /promo', async ({ page }) => {
  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  await page.getByRole('dialog', { name: 'Payment' }).getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL('/promo');
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
});
