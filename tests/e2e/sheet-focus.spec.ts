import { expect, test } from '@playwright/test';

import { newOrder, signUp, silentSocket } from '../helpers';

// #255: when the payment sheet closes, focus goes back to the control that opened it.

test('home Pay, a single-order promo card, and the "Choose an order" chain give focus back to the opener', async ({ page }) => {
  await signUp(page);
  const dxl = await newOrder(page, undefined, 'DXL');
  await newOrder(page);
  await newOrder(page); // two American Eagle orders: that promo asks which one
  await silentSocket(page);
  const sheet = page.getByRole('dialog', { name: 'Payment' });

  await page.goto('/home');
  const pay = page.getByRole('button', { name: `Pay ${dxl.trackingNumber}` });
  await pay.click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();
  await expect(pay).toBeFocused();

  await page.goto('/promo');
  const dxlCard = page.getByRole('button', { name: /DXL/ });
  await dxlCard.click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();
  await expect(dxlCard).toBeFocused();

  const aeCard = page.getByRole('button', { name: /American Eagle/ });
  await aeCard.click();
  await page.getByRole('dialog', { name: 'Choose an order' }).getByRole('button').first().click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();
  await expect(aeCard).toBeFocused();
});

test('Back on /promo?order=… reopens the sheet, and closing it gives focus back to Back', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  await silentSocket(page);
  await page.goto('/home');
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL(`/promo?order=${order.id}`);
  const back = page.getByRole('button', { name: 'Back' });
  await back.click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();
  await expect(back).toBeFocused();
});

test('the declined-payment screen: closing the sheet gives focus back to Pay', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  await page.goto('/home');
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await page.getByRole('button', { name: 'Decline' }).click();
  await expect(page.getByRole('heading', { name: "Payment didn't go through" })).toBeVisible();
  const pay = page.getByRole('button', { name: /^Pay \$/ });
  await pay.click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();
  await expect(pay).toBeFocused();
});
