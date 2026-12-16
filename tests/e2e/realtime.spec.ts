import { expect, test, type Page } from '@playwright/test';

import { DELIVERY_TIMEOUT, newCard, newOrder, setEvent, shot, signUp } from '../helpers';

const paidOrder = async (page: Page) => {
  await signUp(page);
  return newOrder(page, { cardId: (await newCard(page)).id });
};
const trackingRequests = (page: Page) => {
  const seen: number[] = [];
  page.on('request', (r) => /\/api\/orders\/[^/]+\/tracking$/.test(r.url()) && seen.push(Date.now()));
  return seen;
};

test('tracking gets ticks over the WebSocket: no tracking polling while it is open', async ({ page }) => {
  const order = await paidOrder(page);
  let ticks = 0;
  page.on('websocket', (ws) => ws.on('framereceived', (f) => /"type":\s*"tick"/.test(String(f.payload)) && ticks++));
  const polled = trackingRequests(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time')).toBeVisible();
  const first = polled.length; // the first look
  await expect.poll(() => ticks, { timeout: 15_000 }).toBeGreaterThanOrEqual(3);
  expect(polled.length).toBe(first);
});

test('a flight event shows as a row and moves Estimated time', async ({ page }) => {
  test.slow();
  const order = await paidOrder(page);
  setEvent(order.id, 0.3, 'wind', 120);
  await page.goto(`/track/${order.id}`);
  const eta = page.getByRole('region', { name: 'Delivery status' }).locator('span').filter({ hasText: /\d:\d\d [AP]M/ }).first();
  await expect(eta).toBeVisible();
  const before = await eta.textContent();
  await expect(page.getByText('Headwind, +2 min')).toBeVisible({ timeout: DELIVERY_TIMEOUT });
  await expect(page.getByText(/Estimated time moved from/)).toBeVisible();
  expect(await eta.textContent()).not.toBe(before);
  await shot(page, 'tracking-event');
});

test('a dropped WebSocket: tracking is polled every 2 s, then it reconnects with a new ticket', async ({ page }) => {
  const order = await paidOrder(page);
  let attempts = 0;
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => {
    if (++attempts <= 2) return ws.close(); // two refusals: pauses 1 s and 2 s
    const server = ws.connectToServer();
    server.onMessage((m) => ws.send(m));
    ws.onMessage((m) => server.send(m));
  });
  const polled = trackingRequests(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time')).toBeVisible();
  await expect.poll(() => attempts, { timeout: 15_000 }).toBe(3);
  expect(polled.length).toBeGreaterThanOrEqual(2); // the first look and a poll while it was down
  const after = polled.length;
  await page.waitForTimeout(3_000); // connected again: the poll is quiet
  expect(polled.length).toBe(after);
});

test('Delivered toast over another screen, hides by itself', async ({ page }) => {
  test.slow();
  const order = await paidOrder(page);
  const errors: string[] = [];
  page.on('console', (m) => /content security policy/i.test(m.text()) && errors.push(m.text()));
  await page.goto('/profile');
  const toast = page.getByRole('status').filter({ hasText: 'Delivered' });
  await expect(toast).toContainText(order.trackingNumber, { timeout: DELIVERY_TIMEOUT });
  await shot(page, 'delivered-toast');
  await expect(toast).toBeHidden({ timeout: 10_000 });
  expect(errors).toEqual([]);
});

test('the toast View link opens the tracking', async ({ page }) => {
  test.slow();
  const order = await paidOrder(page);
  await page.goto('/profile');
  await page.getByRole('status').filter({ hasText: 'Delivered' }).getByRole('link', { name: 'View' }).click({ timeout: DELIVERY_TIMEOUT });
  await expect(page).toHaveURL(`/track/${order.id}`);
});
