import { expect, test, type Page } from '@playwright/test';

import { DELIVERY_TIMEOUT, newCard, newOrder, newDemo, setEvent, shot, signUp } from '../helpers';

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
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  const first = polled.length; // the first look
  await expect.poll(() => ticks, { timeout: 15_000 }).toBeGreaterThanOrEqual(3);
  expect(polled.length).toBeLessThanOrEqual(first + 1); // the socket's first tick names the order: one more look, then none
});

test('a flight event shows as a row and moves Estimated time', { tag: '@screens' }, async ({ page }) => {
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
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  await expect.poll(() => attempts, { timeout: 15_000 }).toBe(3);
  expect(polled.length).toBeGreaterThanOrEqual(2); // the first look and a poll while it was down
  const after = polled.length;
  await page.waitForTimeout(3_000); // connected again: the poll is quiet (one look for the new socket's first tick)
  expect(polled.length).toBeLessThanOrEqual(after + 1);
});

test('Delivered toast over another screen, hides by itself', { tag: '@screens' }, async ({ page }) => {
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

// The socket stays open but the server's ticks stop after the first one (a broken broadcast).
const silentAfterFirstTick = (page: Page) =>
  page.routeWebSocket(/\/ws\?ticket=/, (ws) => {
    const server = ws.connectToServer();
    let ticks = 0;
    server.onMessage((m) => {
      if (!/"type":\s*"tick"/.test(String(m)) || ++ticks <= 1) ws.send(m);
    });
    ws.onMessage((m) => server.send(m));
  });

test('an open but silent WebSocket: tracking falls back to polling, no notice while the API answers', async ({ page }) => {
  const order = await paidOrder(page);
  await silentAfterFirstTick(page);
  const polled = trackingRequests(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  const first = polled.length;
  await expect.poll(() => polled.length, { timeout: 15_000 }).toBeGreaterThan(first + 1);
  await expect(page.getByText('No live updates. Trying again…')).toBeHidden();
});

test('a silent WebSocket and a failing API: the notice shows in both themes, the last ETA stays, it clears on an answer', { tag: '@screens' }, async ({ page }) => {
  const order = await paidOrder(page);
  await silentAfterFirstTick(page);
  await page.goto(`/track/${order.id}`);
  const eta = page.getByRole('region', { name: 'Delivery status' }).locator('span').filter({ hasText: /\d:\d\d [AP]M/ }).first();
  await expect(eta).toBeVisible();
  const before = await eta.textContent();
  const tracking = /\/api\/orders\/[^/]+\/tracking$/;
  await page.route(tracking, (r) => r.fulfill({ status: 500, json: { detail: 'down' } }));
  const notice = page.getByRole('status').filter({ hasText: 'No live updates. Trying again…' });
  await expect(notice).toBeVisible({ timeout: 15_000 });
  expect(await eta.textContent()).toBe(before);
  await shot(page, 'tracking-stale-dark');
  await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
  await shot(page, 'tracking-stale-light');
  await page.unroute(tracking);
  await expect(notice).toBeHidden({ timeout: 10_000 });
});

// Ticks pass, are dropped, or are turned into "delivered" at will; the socket itself stays open.
const controlledTicks = (page: Page) => {
  const state = { mode: 'live' as 'live' | 'mute' | 'delivered' };
  return page.routeWebSocket(/\/ws\?ticket=/, (ws) => {
    const server = ws.connectToServer();
    server.onMessage((m) => {
      if (!/"type":\s*"tick"/.test(String(m)) || state.mode === 'live') return ws.send(m);
      if (state.mode === 'delivered') ws.send(JSON.stringify({ ...JSON.parse(String(m)), stage: 'delivered', progress: 1 }));
    });
    ws.onMessage((m) => server.send(m));
  }).then(() => state);
};
const tracking = /\/api\/orders\/[^/]+\/tracking$/;
const down = (page: Page) => page.route(tracking, (r) => r.fulfill({ status: 500, json: { detail: 'down' } }));
const noticeText = 'No live updates. Trying again…';

test('ticks come back: the notice goes away and polling stops', async ({ page }) => {
  const order = await paidOrder(page);
  const state = await controlledTicks(page);
  const polled = trackingRequests(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  state.mode = 'mute';
  await down(page);
  const notice = page.getByRole('status').filter({ hasText: noticeText });
  await expect(notice).toBeVisible({ timeout: 15_000 });
  state.mode = 'live';
  await expect(notice).toBeHidden({ timeout: 10_000 });
  await page.waitForTimeout(1_000);
  const after = polled.length;
  await page.waitForTimeout(6_000); // ticks flow: the poll is quiet again
  expect(polled.length).toBe(after);
  await expect(notice).toBeHidden();
});

test('a delivered tick and a failing API: the notice never shows', async ({ page }) => {
  const order = await paidOrder(page);
  const state = await controlledTicks(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  await down(page);
  state.mode = 'delivered'; // one delivered tick, then it goes quiet
  await expect(page.locator('li[aria-current="step"]').filter({ hasText: 'Delivered' })).toBeVisible();
  state.mode = 'mute';
  await page.waitForTimeout(9_000);
  await expect(page.getByRole('status').filter({ hasText: noticeText })).toBeHidden();
});

// #236: a new socket's first tick names every order of the user. The lists refetch once for the whole burst, not once per message.
test('home after the socket connects: the first-tick burst of `order` messages refetches each list once', async ({ page }) => {
  const { cardId } = await newDemo(page);
  await newOrder(page, { cardId });
  await newOrder(page); // unpaid: in the burst too
  let frames = 0;
  const after = new Map<string, number>(); // GET /api/orders… requests made after the first `order` frame, by URL
  page.on('websocket', (ws) => ws.on('framereceived', (f) => /"type":\s*"order"/.test(String(f.payload)) && frames++));
  page.on('request', (r) => frames && r.method() === 'GET' && /\/api\/orders(\?|$)/.test(r.url()) && after.set(r.url(), (after.get(r.url()) ?? 0) + 1));
  await page.goto('/home');
  await expect.poll(() => frames, { timeout: 15_000 }).toBeGreaterThanOrEqual(3);
  await page.waitForTimeout(2_000);
  expect(after.size).toBeGreaterThan(0);
  expect(Math.max(...after.values())).toBeLessThanOrEqual(2); // one per burst; two if its frames came over 50 ms apart
});
