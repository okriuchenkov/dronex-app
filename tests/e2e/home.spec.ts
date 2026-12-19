import { expect, test, type Page } from '@playwright/test';

import { addToCart, loginAs, newCard, newOrder, payBodies, setHold, shot, signUp, silentSocket } from '../helpers';

// The demo account is shared by every test in the run: tests here only read it. Payments go to fresh users
// (their own card and order through the API); the demo's own payment is in promo.spec.ts (@demo-writes).
const section = (page: Page, name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });
const usd = (n: number) => `$${Number.isInteger(n) ? n : n.toFixed(2)}`;

test.describe('demo', () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page);
    await page.goto('/home');
  });

  test('three sections, search trims and ignores case, empty result, clear', { tag: '@screens' }, async ({ page }) => {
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
    await expect(page).toHaveURL(/\/track\/[0-9a-f-]{36}$/);
  });

  test('payment sheet: totals from the server, a bad CVV is stopped in the browser', { tag: '@screens' }, async ({ page }) => {
    const bodies = payBodies(page);
    await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
    const sheet = page.getByRole('dialog', { name: 'Payment' });
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await expect(sheet.getByText('**** 0055')).toBeVisible();
    await expect(sheet.getByText('Delivery:')).toBeVisible();
    await expect(sheet.getByText('$22', { exact: true })).toBeVisible();
    await expect(sheet.getByText('$2.84')).toBeVisible();
    await expect(sheet.getByText('Goods:')).toBeVisible(); // the seeded order's goods (M6b): one cap, $18
    await expect(sheet.locator('dd').getByText('$18', { exact: true })).toBeVisible();
    const pay = sheet.getByRole('button', { name: 'Pay $42.84' }); // what the server charges: 18 + 22 + 2.84
    await expect(pay).toBeVisible();
    await shot(page, 'payment');

    const cvv = sheet.getByPlaceholder('Enter CVV');
    await cvv.fill('12');
    await pay.click();
    await expect(sheet.getByText('CVV must be 3 or 4 digits')).toBeVisible();
    await expect(cvv).toHaveAttribute('aria-invalid', 'true');
    expect(bodies).toEqual([]); // nothing was sent
  });
});

test.describe('fresh user', () => {
  let card: { id: string; last4: string };
  let order: Awaited<ReturnType<typeof newOrder>>;

  test.beforeEach(async ({ page }) => {
    await signUp(page);
    card = await newCard(page);
    order = await newOrder(page);
    // These tests are about the payment request: the first-tick refetch (#236) of the cards and the order, about a second
    // after home opens, would show a change made "in another tab" before the click that is meant to meet it.
    await silentSocket(page);
    await page.goto('/home');
  });

  test('payment: only the card id leaves the browser, double click pays once', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const bodies = payBodies(page);

    await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
    const sheet = page.getByRole('dialog', { name: 'Payment' });
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await expect(sheet.getByText(`**** ${card.last4}`)).toBeVisible();
    await sheet.getByPlaceholder('Enter CVV').fill('123');
    await sheet.getByRole('button', { name: `Pay ${usd(Math.round((order.goods + order.amount + order.taxes) * 100) / 100)}` }).dblclick();
    await expect(sheet).toBeHidden();
    await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
    expect(bodies).toEqual([{ method: 'card', cardId: card.id, version: 1 }]); // one request, no CVV, no empty promoId
    await expect(page.getByText('already been paid')).toHaveCount(0);
    expect(errors).toEqual([]);
  });

  test('payment is locked while the request runs: button disabled, sheet stays open', async ({ page }) => {
    let release = () => {};
    const held = new Promise<void>((r) => (release = r));
    await page.route('**/api/orders/*/pay', async (route) => (await held, route.continue()));
    await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
    const sheet = page.getByRole('dialog', { name: 'Payment' });
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await sheet.getByPlaceholder('Enter CVV').fill('123');
    await sheet.locator('button[type=submit]').click();
    await expect(sheet.locator('button[type=submit]')).toBeDisabled();
    await page.keyboard.press('Escape');
    await expect(sheet).toBeVisible();
    release();
    await expect(sheet).toBeHidden();
  });

  test('a tap on Pay while the list reloads after a payment opens no sheet', async ({ page }) => {
    let hold = false;
    let release = () => {};
    const held = new Promise<void>((r) => (release = r));
    await page.route('**/api/orders', async (route) => (hold && (await held), route.continue()));
    await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
    const sheet = page.getByRole('dialog', { name: 'Payment' });
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await sheet.getByPlaceholder('Enter CVV').fill('123');
    hold = true;
    const reload = page.waitForRequest((r) => r.method() === 'GET' && r.url().endsWith('/api/orders'));
    await sheet.locator('button[type=submit]').click();
    await reload; // wait for the refetch itself (held below), not for time
    await expect(sheet).toBeHidden(); // payment answered, the list refetch is still pending
    await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click({ force: true }); // the old list still shows Pay
    await page.waitForTimeout(300); // the old list would have opened the sheet by now
    await expect(page.getByRole('dialog')).toHaveCount(0);
    release();
    await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
  });

  test('server refusals are shown in words: card gone, order already paid', async ({ page }) => {
    await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
    const sheet = page.getByRole('dialog', { name: 'Payment' });
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await expect(sheet.getByText(`**** ${card.last4}`)).toBeVisible();
    await sheet.getByPlaceholder('Enter CVV').fill('123');

    expect((await page.request.delete(`/api/cards/${card.id}`)).status()).toBe(204); // removed in another tab
    await sheet.locator('button[type=submit]').click();
    await expect(sheet.getByRole('alert')).toHaveText('Choose a card');

    const other = await newCard(page);
    expect((await page.request.post(`/api/orders/${order.id}/pay`, { data: { cardId: other.id } })).status()).toBe(200);
    await sheet.locator('button[type=submit]').click();
    await expect(sheet.getByRole('alert')).toHaveText('This order has already been paid');
  });
});

test('the card of an unpaid order shows its hold only in the last 5 minutes, then "Reservation expired"', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', 'Meds Pharmacy');
  const order = await newOrder(page);
  const card = section(page, 'Expecting payment').locator('article', { hasText: order.trackingNumber });
  await page.goto('/home');
  await expect(card).toBeVisible();
  await expect(card.getByText(/Reserved|Reservation/)).toHaveCount(0); // 15 minutes left

  setHold(order.id, 272);
  await page.reload();
  await expect(card.getByText(/^Reserved for [0-4]:\d\d more$/)).toBeVisible();

  setHold(order.id, -5);
  await page.reload();
  await expect(card.getByText('Reservation expired')).toBeVisible();
  await shot(page, 'home-hold-expired');
  await card.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click(); // Pay stays: the server counts the goods again
  await expect(page.getByRole('dialog', { name: 'Payment' })).toBeVisible();
});

test('a failed orders load says so, "Try again" loads the data', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await silentSocket(page); // else the first-tick refetch (#236) can load the list before the click on "Try again"
  await page.route('**/api/orders*', (r) => r.fulfill({ status: 500, json: { message: 'Unavailable', field: null } }));
  await page.goto('/home');
  await expect(page.getByRole('alert').filter({ hasText: 'Couldn’t load your orders.' })).toBeVisible();
  await shot(page, 'home-load-error');
  await page.unroute('**/api/orders*');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('article').first()).toBeVisible();
  await expect(page.getByRole('alert').filter({ hasText: 'Couldn’t load' })).toHaveCount(0);
});
