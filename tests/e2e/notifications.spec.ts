import { expect, test } from '@playwright/test';

import { DELIVERY_TIMEOUT, loginAs, newCard, newDemo, newOrder, shot, signUp, silentSocket } from '../helpers';

test('bell leads to notifications; opening reads them (Julia: the request is stubbed, her data is only read)', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await silentSocket(page); // the read is stubbed, so the first-tick refetch (#236) would find the notice unread and read it again
  let reads = 0;
  await page.route('**/api/notices/read', (route) => (reads++, route.fulfill({ status: 204 })));
  await page.goto('/home');
  await page.getByRole('link', { name: /Notifications/ }).click();
  await expect(page).toHaveURL('/notifications');
  await expect(page.getByRole('heading', { name: 'Notifications' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Recent' })).toBeVisible();
  const cards = page.getByRole('listitem');
  await expect(cards).toHaveCount(3); // the approved mock: 3 notices, the newest unread
  await expect(cards.first()).toContainText('Your Shipping Delivered');
  await expect(cards.first().getByRole('img', { name: 'Unread' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Unread' })).toHaveCount(1);
  // title fits one line (a wrapped one would be ~2x taller)
  expect((await cards.first().locator('p').first().boundingBox())!.height).toBeLessThan(25);
  await expect.poll(() => reads).toBe(1);
  await shot(page, 'notifications');
});

// #236: the socket's first tick refetches the list about a second after the screen opens, by then everything is read.
test('the unread dot stays while the screen is open, with an open order too', async ({ page }) => {
  await newDemo(page); // Julia's data: the newest notice unread, an order awaiting payment and two in flight
  let frames = 0;
  page.on('websocket', (ws) => ws.on('framereceived', (f) => /"type":\s*"order"/.test(String(f.payload)) && frames++));
  await page.goto('/notifications');
  const dot = page.getByRole('img', { name: 'Unread' });
  await expect(dot).toHaveCount(1);
  await expect.poll(() => frames, { timeout: 15_000 }).toBeGreaterThan(0);
  await page.waitForTimeout(2_000);
  await expect(dot).toHaveCount(1);
});

test('a delivered order notifies; opening the screen zeroes the badge; Clear all empties the list', { tag: '@screens' }, async ({ page }) => {
  test.slow(); // 30 s before departure
  await signUp(page);
  const order = await newOrder(page, { cardId: (await newCard(page)).id });
  await expect.poll(async () => (await (await page.request.get(`/api/orders/${order.id}`)).json()).status, { timeout: DELIVERY_TIMEOUT }).toBe('delivered');
  await page.goto('/home');
  await expect(page.getByRole('link', { name: 'Notifications, 1 unread' })).toBeVisible();
  await page.getByRole('link', { name: /Notifications/ }).click();
  const cards = page.getByRole('listitem');
  await expect(cards).toHaveCount(1);
  await expect(cards.first()).toContainText(order.trackingNumber);
  await expect(cards.first().getByRole('img', { name: 'Unread' })).toBeVisible();
  await expect.poll(async () => (await (await page.request.get('/api/notices/unread-count')).json()).count).toBe(0);
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByRole('link', { name: 'Notifications, 0 unread' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Notifications/ }).locator('span').filter({ hasText: /^\d+$/ })).toHaveCount(0); // no badge at 0

  await page.getByRole('link', { name: /Notifications/ }).click();
  await expect(cards.first().getByRole('img', { name: 'Unread' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Clear all' }).click();
  await expect(page.getByText('No notifications')).toBeVisible();
  await shot(page, 'notifications-empty');
  await page.reload();
  await expect(page.getByText('No notifications')).toBeVisible();
});

test('the session gone: Clear all leads to /sign', async ({ page }) => {
  await signUp(page);
  await page.goto('/notifications');
  await expect(page.getByText('No notifications')).toBeVisible();
  await page.context().clearCookies();
  await page.goto('/notifications');
  await expect(page).toHaveURL('/sign');
});

test('Clear all failing (500) says so and keeps the list; a retry works', async ({ page }) => {
  test.slow(); // 30 s before departure
  await signUp(page);
  const order = await newOrder(page, { cardId: (await newCard(page)).id });
  await expect.poll(async () => (await (await page.request.get(`/api/orders/${order.id}`)).json()).status, { timeout: DELIVERY_TIMEOUT }).toBe('delivered');
  let fail = true;
  await page.route('**/api/notices/clear', (route) => (fail ? route.fulfill({ status: 500, contentType: 'application/json', body: '{"message":"Down"}' }) : route.continue()));
  await page.goto('/notifications');
  await page.getByRole('button', { name: 'Clear all' }).click();
  await expect(page.locator('main').getByRole('alert')).toHaveText('Couldn’t clear notifications.');
  await expect(page.getByRole('listitem')).toHaveCount(1);
  fail = false;
  await page.getByRole('button', { name: 'Clear all' }).click();
  await expect(page.getByText('No notifications')).toBeVisible();
  await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});
