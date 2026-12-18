import { expect, test, type Page } from '@playwright/test';

import { demoOrderId, loginAs, newCard, newOrder, payBodies, shot, signUp } from '../helpers';

const section = (page: Page, name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

test('promos from the server; another shop\'s promo is not applied; a promo used meanwhile is refused in words; a used promo is not offered again', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signUp(page);
  const card = await newCard(page);
  await newOrder(page);
  const order = await newOrder(page); // the newest: the promo screen applies a promo to it (both are American Eagle orders)
  await page.goto('/home');

  await page.getByRole('link', { name: 'Promo' }).click();
  await expect(page).toHaveURL('/promo');
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Promo' })).toHaveAttribute('aria-current', 'page');

  const promos = page.getByRole('listitem');
  await expect(promos).toHaveCount(3);
  for (const [i, [shop, title]] of [['American Eagle', '-20% on delivery'], ['DXL', '-5% on delivery'], ['Samsung Service Center', '-20% on delivery']].entries()) {
    await expect(promos.nth(i)).toContainText(shop);
    await expect(promos.nth(i)).toContainText(title);
    await expect(promos.nth(i)).toContainText(/\d{2}\/\d{2}\/\d{4} - \d{2}\/\d{2}\/\d{4}/);
  }
  // every promo logo actually loads
  for (const img of await page.locator('main img').all()) await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  await shot(page, 'promo');

  // #242: a promo is for its own shop's orders: no sheet for another shop's promo, and the server refuses it too
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await page.getByRole('button', { name: /Samsung/ }).click();
  await expect(page.locator('main p[role=status]')).toHaveText('No Samsung Service Center orders awaiting payment');
  await expect(sheet).toBeHidden();
  await shot(page, 'promo-other-shop');
  const list: { id: string; shop: string }[] = await (await page.request.get('/api/promos')).json();
  const refused = await page.request.post(`/api/orders/${order.id}/pay`, { data: { cardId: card.id, promoId: list.find((p) => p.shop === 'Samsung Service Center')!.id } });
  expect([refused.status(), (await refused.json()).message]).toEqual([422, 'This promo is for another shop']);

  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.locator('main p[role=status]')).toHaveText('');
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText(`**** ${card.last4}`)).toBeVisible();
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeVisible();

  // the same promo spent on the other order in another tab: the server says no, the sheet says why
  const promoId = list.find((p) => p.shop === 'American Eagle')!.id;
  const [first] = (await (await page.request.get('/api/orders')).json()).filter((o: { id: string }) => o.id !== order.id);
  expect((await page.request.post(`/api/orders/${first.id}/pay`, { data: { cardId: card.id, promoId } })).status()).toBe(200);
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.locator('button[type=submit]').click();
  await expect(sheet.getByRole('alert')).toHaveText('Promo already used');
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();

  await page.reload();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.getByText('Promo already used')).toBeVisible();
  await expect(sheet).toBeHidden();
  expect(errors).toEqual([]);
});

test('Promocode in the home payment sheet leads to /promo', async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  await page.getByRole('dialog', { name: 'Payment' }).getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL('/promo');
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
});

// Pays the shared demo order: the 'demo-writes' project runs it once, after every test that reads the demo.
test('demo pays FD554385773PW with a promo: in flight, after a reload too; only card and promo ids are sent; the promo is spent', { tag: '@demo-writes' }, async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const bodies = payBodies(page);
  await loginAs(page);
  await page.goto('/home');

  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  await page.getByRole('dialog', { name: 'Payment' }).getByRole('link', { name: 'Promocode' }).click();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText('**** 0055')).toBeVisible();
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('$22', { exact: true })).toBeVisible();
  await expect(sheet.getByText('−$4.40')).toBeVisible();
  await expect(sheet.getByText('$2.84')).toBeVisible();
  const pay = sheet.getByRole('button', { name: 'Pay $20.44' });
  await shot(page, 'promo-payment');
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await pay.dblclick();
  await expect(sheet).toBeHidden();

  expect(bodies).toHaveLength(1);
  expect(Object.keys(bodies[0] as object).sort()).toEqual(['cardId', 'method', 'promoId', 'version']); // no CVV

  await page.reload();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.getByText('Promo already used')).toBeVisible();

  await page.goto('/home');
  for (let i = 0; i < 2; i++) {
    await expect(section(page, 'Current activity').getByText('FD554385773PW')).toBeVisible();
    await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
    await page.reload();
  }

  await page.getByRole('button', { name: 'Track FD554385773PW' }).click();
  await expect(page).toHaveURL(`/track/${await demoOrderId(page, 'FD554385773PW')}`);
  await expect(page.locator('[aria-current="step"]')).toContainText('Accepted');
  // runs after every other test: nothing else changed Julia's cards (journey adds its card to a fresh user)
  expect(await (await page.request.get('/api/cards')).json()).toHaveLength(2);
  expect(errors).toEqual([]);
});
