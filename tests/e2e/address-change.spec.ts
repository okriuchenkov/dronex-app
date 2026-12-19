import { expect, test, type Page } from '@playwright/test';

import { newCard, newOrder, payBodies, shot, signUp } from '../helpers';

// Changing the address of an unpaid order from the payment sheet (M5c). Fresh user in every test.

// The sheet fetches its own copy of the order (the banner "The order has changed" depends on it): a test that changes the order
// elsewhere or pays must let that answer in first, or under load the answer lands after the change and the banner never shows.
const sheetsOrder = (page: Page) => page.waitForResponse((r) => r.request().method() === 'GET' && /\/api\/orders\/[^/?]+$/.test(r.url()));

async function openSheet(page: Page, trackingNumber: string) {
  await page.goto('/home');
  const loaded = sheetsOrder(page);
  await page.getByRole('button', { name: `Pay ${trackingNumber}` }).click();
  await loaded;
  return page.getByRole('dialog', { name: 'Payment' });
}

const money = (s: string | null) => Number(s!.replace(/[^\d.]/g, ''));

test('change the address: old and new price, saved, and the payment charges the new total', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  await expect(sheet.getByText('Deliver to')).toBeVisible();
  await expect(sheet.getByText('34 Worth St, New York')).toBeVisible();
  await shot(page, 'address-row');

  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await expect(change.getByRole('button', { name: 'Save address' })).toBeDisabled();
  await change.getByPlaceholder('Enter delivery address').fill('battery');
  await shot(page, 'address-suggestions');
  await change.getByRole('button', { name: /1 Battery Park Plaza/ }).click();
  await expect(change.getByRole('button', { name: /1 Battery Park Plaza/ })).toBeHidden(); // the list is done with
  await expect(change.getByRole('columnheader').or(change.getByText('Now', { exact: true }))).toBeVisible();
  await expect(change.getByText('Flight time')).toBeVisible();
  await shot(page, 'address-compare');
  const total = money(await change.locator('dl > div', { hasText: 'Total' }).locator('dd').nth(1).textContent());
  expect(total).not.toBe(order.goods + order.amount + order.taxes);

  await change.getByRole('button', { name: 'Save address' }).click();
  await expect(sheet).toBeVisible();
  await expect(sheet.getByText('1 Battery Park Plaza, New York')).toBeVisible();
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toHaveText(`Pay $${total.toFixed(2)}`);
  await expect(sheet.getByText('The order has changed.')).toBeHidden(); // our own save is not news

  const bodies = payBodies(page);
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet).toBeHidden();
  expect(bodies).toEqual([{ method: 'card', cardId: card.id, version: 2 }]);
  const payments: { amountUsd: number }[] = await (await page.request.get('/api/payments')).json();
  expect(payments).toHaveLength(1);
  expect(payments[0].amountUsd).toBeCloseTo(total, 2);
});

test('keep the current address: nothing is saved', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await change.getByPlaceholder('Enter delivery address').fill('wall');
  await change.getByRole('button', { name: /26 Wall St/ }).click();
  await change.getByRole('button', { name: 'Keep current address' }).click();
  await expect(sheet.getByText('34 Worth St, New York')).toBeVisible();
  expect((await (await page.request.get(`/api/orders/${order.id}`)).json()).version).toBe(1);
});

test('out of the area: the server text at the field, Save stays off', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  await page.route('**/api/addresses/suggest*', (r) =>
    r.fulfill({ json: [{ label: '1 Main St, Brooklyn, NY', lng: -73.99, lat: 40.69 }] }));
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  const field = change.getByPlaceholder('Enter delivery address');
  await field.fill('main');
  await change.getByRole('button', { name: /1 Main St/ }).click();
  await expect(change.getByText("We don't deliver there yet")).toBeVisible();
  await expect(field).toHaveAttribute('aria-invalid', 'true');
  await expect(change.getByText('Choose an address south of Houston St')).toBeVisible();
  await expect(change.getByRole('button', { name: 'Save address' })).toBeDisabled();
  await shot(page, 'address-out-of-area');
});

test('busy: Saving… with the field and Keep disabled', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await change.getByPlaceholder('Enter delivery address').fill('wall');
  await change.getByRole('button', { name: /26 Wall St/ }).click();
  await expect(change.getByText('Total')).toBeVisible();
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route('**/api/orders/*/address', async (r) => (await held, r.continue()));
  await change.getByRole('button', { name: 'Save address' }).click();
  await expect(change.getByRole('button', { name: 'Saving…' })).toBeDisabled();
  await expect(change.getByPlaceholder('Enter delivery address')).toBeDisabled();
  await expect(change.getByRole('button', { name: 'Keep current address' })).toBeDisabled();
  await expect(change.getByRole('button', { name: 'Clear address' })).toBeHidden();
  await shot(page, 'address-saving');
  release();
  await expect(sheet.getByText('26 Wall St, New York')).toBeVisible();
});

test('a stale tab (no WebSocket): paying shows the banner and the new price, and charges nothing', { tag: '@screens' }, async ({ page, context }) => {
  await signUp(page);
  await newCard(page);
  const order = await newOrder(page);
  const other = await context.newPage(); // same user (cookies are shared), "another tab"
  await other.route('**/api/realtime/ticket', (r) => r.abort());
  const sheet = await openSheet(other, order.trackingNumber);
  await expect(sheet.getByText('34 Worth St, New York')).toBeVisible();
  const was = money(await sheet.getByRole('button', { name: /^Pay \$/ }).textContent());

  const [shop] = await (await page.request.get('/api/shops')).json();
  expect(shop).toBeTruthy();
  const r = await page.request.patch(`/api/orders/${order.id}/address`, {
    data: { address: { label: '1 Battery Park Plaza, New York', lng: -74.014, lat: 40.704 }, version: 1 },
  });
  expect(r.status()).toBe(200);
  const bodies = payBodies(other);
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet.getByRole('alert')).toContainText('The order has changed.');
  await expect(sheet.getByText('1 Battery Park Plaza, New York')).toBeVisible();
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).not.toHaveText(`Pay $${was.toFixed(2)}`);
  expect(bodies).toEqual([{ method: 'mono', version: 1 }]);
  expect(await (await page.request.get('/api/payments')).json()).toEqual([]);
  expect((await (await page.request.get(`/api/orders/${order.id}`)).json()).status).toBe('awaiting_payment');
  await shot(other, 'address-order-changed');
});

test('a second tab with the WebSocket sees the new price without a reload', async ({ page, context }) => {
  await signUp(page);
  const order = await newOrder(page);
  const other = await context.newPage();
  const socket = other.waitForEvent('websocket');
  const sheet = await openSheet(other, order.trackingNumber);
  await expect(sheet.getByText('34 Worth St, New York')).toBeVisible();
  await socket;
  // The server notes the order's version when the socket subscribes; a change before that is not news.
  // So change the address (alternating) until the tab shows the latest one.
  const places = [
    { label: '1 Battery Park Plaza, New York', lng: -74.014, lat: 40.704 },
    { label: '26 Wall St, New York', lng: -74.01, lat: 40.707 },
  ];
  let version = 1;
  let latest: { goods: number; amount: number; taxes: number; address: string } | undefined;
  await expect(async () => {
    const r = await page.request.patch(`/api/orders/${order.id}/address`, { data: { address: places[version % 2], version } });
    expect(r.status()).toBe(200);
    latest = await r.json();
    version++;
    await expect(sheet.getByText(latest!.address)).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 20_000 });
  await expect(sheet.getByRole('alert')).toContainText('The order has changed.');
  const total = latest!.goods + latest!.amount + latest!.taxes;
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toHaveText(`Pay $${total.toFixed(2)}`);
});

test('the price cannot be calculated (500): the reason is shown and Keep current address works', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  await page.route('**/api/orders/quote', (r) => r.fulfill({ status: 500, json: { message: 'The server is down' } }));
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await change.getByPlaceholder('Enter delivery address').fill('wall');
  await change.getByRole('button', { name: /26 Wall St/ }).click();
  await expect(change.getByRole('alert')).toContainText('The server is down');
  await expect(change.getByRole('button', { name: 'Save address' })).toBeDisabled();
  await shot(page, 'address-quote-failed');
  await change.getByRole('button', { name: 'Keep current address' }).click();
  await expect(sheet.getByText('34 Worth St, New York')).toBeVisible();
});

test('live map before takeoff: the line under Cancel order', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page, { cardId: card.id });
  await page.goto(`/track/${order.id}`);
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeVisible();
  await expect(page.getByText('Need another address? Cancel for a full refund and order again.')).toBeVisible();
  await shot(page, 'tracking-address-line');
});

test('a selected promo stays selected after the address changes; its discount is recalculated', async ({ page }) => {
  // No socket: the first realtime tick refetches the unpaid orders and the promo cards are disabled meanwhile, so a tap landing then is lost.
  await page.route('**/api/realtime/ticket', (r) => r.abort());
  await signUp(page);
  const order = await newOrder(page, undefined, 'DXL');
  let sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await page.getByRole('button', { name: /DXL/ }).click(); // -5 %
  sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet.getByText('DXL -5% on delivery')).toBeVisible();

  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await change.getByPlaceholder('Enter delivery address').fill('battery');
  await change.getByRole('button', { name: /1 Battery Park Plaza/ }).click();
  await change.getByRole('button', { name: 'Save address' }).click();
  await expect(sheet.getByText('1 Battery Park Plaza, New York')).toBeVisible();

  const now = await (await page.request.get(`/api/orders/${order.id}`)).json();
  const cents = Math.round(now.amount * 100);
  const discount = Math.floor((cents * 5 + 50) / 100); // half up, as the server
  const total = (Math.round(now.goods * 100) + cents - discount + Math.round(now.taxes * 100)) / 100; // the promo takes delivery only
  await expect(sheet.getByText('DXL -5% on delivery')).toBeVisible(); // still selected
  await expect(sheet.getByText(`−$${(discount / 100).toFixed(2)}`)).toBeVisible();
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toHaveText(`Pay $${total.toFixed(2)}`);
});

// After "The order has changed" the banner and the Pay button with the new total are on screen together (375x812), for every layout of the sheet.
for (const [name, card, promo] of [['card', true, false], ['card + promo', true, true], ['mono + promo', false, true]] as const) {
  test(`order changed: banner and Pay are in view (${name})`, { tag: '@screens' }, async ({ page, context }) => {
    await signUp(page);
    await newCard(page);
    const order = await newOrder(page, undefined, 'DXL');
    const other = await context.newPage();
    await other.route('**/api/realtime/ticket', (r) => r.abort());
    let sheet = await openSheet(other, order.trackingNumber);
    if (promo) {
      await sheet.getByRole('link', { name: 'Promocode' }).click();
      const reloaded = sheetsOrder(other); // the sheet is mounted again after the promo
      await other.getByRole('button', { name: /DXL/ }).click();
      sheet = other.getByRole('dialog', { name: 'Payment' });
      await expect(sheet.getByText('DXL -5% on delivery')).toBeVisible();
      await reloaded;
    }
    if (card) {
      await sheet.getByRole('radio', { name: /Saved card/ }).check();
      await sheet.getByPlaceholder('Enter CVV').fill('123');
    }
    const r = await page.request.patch(`/api/orders/${order.id}/address`, {
      data: { address: { label: '1 Battery Park Plaza, New York', lng: -74.014, lat: 40.704 }, version: 1 },
    });
    expect(r.status()).toBe(200);
    await sheet.getByRole('button', { name: /^Pay \$/ }).click();
    const banner = sheet.getByRole('alert');
    await expect(banner).toContainText('The order has changed.');
    await expect(sheet.getByText('1 Battery Park Plaza, New York')).toBeVisible();
    await expect(banner).toBeInViewport({ ratio: 1 });
    await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toBeInViewport({ ratio: 1 });
    await shot(other, `address-order-changed-${name.replace(/ \+ /g, '-')}`);
  });
}

// On a short screen the sticky banner must not cover the field that keyboard focus scrolls into view.
{
  test('order changed: focus is not hidden under the banner (375x667)', { tag: '@screens' }, async ({ page, context }, info) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await signUp(page);
    await newCard(page);
    const order = await newOrder(page);
    const other = await context.newPage();
    await other.setViewportSize({ width: 375, height: 667 });
    await other.route('**/api/realtime/ticket', (r) => r.abort());
    const sheet = await openSheet(other, order.trackingNumber);
    await sheet.getByRole('radio', { name: /Saved card/ }).check();
    await sheet.getByPlaceholder('Enter CVV').fill('123');
    const r = await page.request.patch(`/api/orders/${order.id}/address`, {
      data: { address: { label: '1 Battery Park Plaza, New York', lng: -74.014, lat: 40.704 }, version: 1 },
    });
    expect(r.status()).toBe(200);
    await sheet.getByRole('button', { name: /^Pay \$/ }).click();
    const banner = sheet.getByRole('alert');
    await expect(banner).toContainText('The order has changed.');
    const pay = sheet.getByRole('button', { name: /^Pay \$/ });
    await pay.focus();
    await sheet.evaluate((el) => el.querySelectorAll('*').forEach((n) => { n.scrollTop = n.scrollHeight; }));
    const change = sheet.getByRole('button', { name: 'Change address' });
    for (let i = 0; i < 15 && !(await change.evaluate((el) => el === document.activeElement)); i++) await other.keyboard.press('Shift+Tab');
    await expect(change).toBeFocused();
    await other.waitForTimeout(300); // smooth scrolling settles
    const b = (await banner.boundingBox())!;
    const c = (await change.boundingBox())!;
    expect(c.y).toBeGreaterThanOrEqual(b.y + b.height);
    await other.screenshot({ path: `test-results/screens/address-order-changed-short-viewport-${info.project.name}.png`, animations: 'disabled', caret: 'initial' }); // as the user sees it (667 px)
    await shot(other, 'address-order-changed-short');
  });
}
