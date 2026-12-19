import { expect, test, type Page } from '@playwright/test';

import { newDemo, newOrder, planOrder, shot, signUp, newCard } from '../helpers';

// M5d: the fleet on the screens (waiting for a drone, the drone's name, a breakdown). A fresh demo account in every test:
// DX-01 and DX-02 are in the air for hours, so the first new order takes DX-03 and the second waits for it.

async function twoOrders(page: Page) {
  const { cardId } = await newDemo(page);
  const first = await newOrder(page, { cardId });
  const second = await newOrder(page, { cardId });
  return { cardId, first, second };
}

async function orderSummary(page: Page) {
  await page.goto('/order');
  await page.getByRole('button', { name: /American Eagle/ }).click();
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  await expect(page.getByRole('heading', { name: 'Order summary' })).toBeVisible();
}

test('the second order waits for the drone: order screen, map, home, then takeoff', { tag: '@screens' }, async ({ page }) => {
  test.slow();
  const { first, second } = await twoOrders(page);
  // Both real flights are over about 2 s after the hold (FLIGHT_SCALE), which a loaded machine can spend opening the
  // order screen: keep DX-03 busy for minutes for the quote. The second order's own takeoff is already fixed.
  // Takeoff in 20 s, not 30: later than the hold after its payment would make the first order a waiting one on home.
  planOrder(first.id, 20, 200);

  // order screen, step 3: the flight-time card says the drones are busy
  await orderSummary(page);
  const line = page.getByRole('status').filter({ hasText: 'All drones are busy.' });
  await expect(line).toContainText(/Takeoff in about \d+ min\./);
  await expect(line).toContainText('This time is an estimate. It is fixed only when you pay.');
  await shot(page, 'fleet-order-waiting');

  // the map: why, when, which drone
  await page.goto(`/track/${second.id}`);
  await expect(page.getByText(/All drones are busy\. Yours leaves at \d{1,2}:\d\d [AP]M/)).toBeVisible();
  await expect(page.getByText('Your drone')).toBeVisible();
  await expect(page.getByText('DX-03')).toBeVisible();
  await expect(page.getByRole('timer')).toContainText('Takeoff in');
  await shot(page, 'fleet-map-waiting');

  // home: the chip says when it leaves
  await page.goto('/home');
  const card = page.getByRole('article').filter({ hasText: second.trackingNumber });
  await expect(card).toContainText(/Leaves \d{1,2}:\d\d [AP]M/);
  await expect(card).toContainText('Waiting for a drone');
  await expect(page.getByRole('article').filter({ hasText: first.trackingNumber })).not.toContainText('Waiting for a drone');
  await card.evaluate((e) => e.scrollIntoView({ block: 'start' })); // the floating tab bar must not cover it
  await shot(page, 'fleet-home-waiting');

  // it takes off: the countdown, the demo box and the waiting line are gone, the drone's name stays
  await page.goto(`/track/${second.id}`);
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeHidden({ timeout: 60_000 });
  await expect(page.getByRole('timer')).toBeHidden();
  await expect(page.getByText('DX-03')).toBeVisible();
  await expect(page.getByText('Simulate a breakdown')).toBeHidden();
});

test('the first order has a drone and no waiting line; a registered user sees no breakdown action', { tag: '@screens' }, async ({ page }) => {
  const { first } = await twoOrders(page);
  await page.goto(`/track/${first.id}`);
  await expect(page.getByText('DX-03')).toBeVisible();
  await expect(page.getByText('All drones are busy.')).toBeHidden();
  await expect(page.getByRole('timer')).toBeVisible();
  await expect(page.getByText('Demo account only.')).toBeVisible();
  await shot(page, 'fleet-map-free-drone');
  await page.getByText('Simulate a breakdown').focus();
  await shot(page, 'fleet-demo-focus');

  await signUp(page);
  const order = await newOrder(page, { cardId: (await newCard(page)).id });
  await page.goto(`/track/${order.id}`);
  await expect(page.getByRole('timer')).toBeVisible();
  await expect(page.getByText('Simulate a breakdown')).toBeHidden();
  await expect(page.getByText('DEMO', { exact: true })).toBeHidden();
});

test('an order from before the fleet shows no drone row', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page, { cardId: (await newCard(page)).id });
  await page.route('**/api/orders/*/tracking', async (route) => {
    const t = await (await route.fetch()).json();
    await route.fulfill({ json: { ...t, drone: null } });
  });
  await page.goto(`/track/${order.id}`);
  await expect(page.getByRole('timer')).toBeVisible();
  await expect(page.getByText('Your drone')).toBeHidden();
  await page.unrouteAll({ behavior: 'ignoreErrors' }); // a request for the socket's first-tick `order` may still be in the route
});

test('a waiting order can be cancelled: full refund in the transactions', async ({ page }) => {
  const { second } = await twoOrders(page);
  await page.goto(`/track/${second.id}`);
  await page.getByRole('button', { name: 'Cancel order' }).click();
  await page.getByRole('dialog', { name: 'Cancel this order?' }).getByRole('button', { name: 'Cancel order' }).click();
  await expect(page.getByText('Order cancelled', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'View transactions' }).click();
  const refund = page.getByRole('listitem').filter({ hasText: second.trackingNumber }).filter({ hasText: 'Refund' });
  await expect(refund.first()).toContainText('Refunded');
});

test('a failed breakdown request shows the error, nothing else changes', { tag: '@screens' }, async ({ page }) => {
  const { first } = await twoOrders(page);
  await page.route('**/api/orders/*/breakdown', (route) => route.fulfill({ status: 500, json: { message: 'Down' } }));
  await page.goto(`/track/${first.id}`);
  await page.getByText('Simulate a breakdown').click();
  await expect(page.getByRole('alert').filter({ hasText: 'simulate' })).toHaveText("Couldn't simulate a breakdown. Try again.");
  await expect(page.getByRole('timer')).toBeVisible();
  await shot(page, 'fleet-demo-error');
});

// A breakdown on the open map: the takeoff time moves, the notice appears (not stored: a reload clears it).
// planOrder: the first order flies for 200 s from 40 s on, the second is planned to leave inside that flight (a plan only
// a breakdown could produce): the re-slot puts it behind the first one, or on another drone that is free earlier.
async function breakdownSetup(page: Page, secondDroneFreeIn?: number) {
  const { first, second } = await twoOrders(page);
  if (secondDroneFreeIn !== undefined) {
    const seeded: { id: string; drone?: string }[] = await (await page.request.get('/api/orders')).json();
    planOrder(seeded.find((o) => o.drone === 'DX-02')!.id, -10, secondDroneFreeIn + 10); // in the air, lands in `secondDroneFreeIn` s
  }
  planOrder(first.id, 40, 200);
  planOrder(second.id, 41, 10); // inside the first flight: after the breakdown it goes behind it (240 s) or to another drone
  await page.goto(`/track/${second.id}`);
  await expect(page.getByText('Your drone')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'had a problem' })).toBeHidden();
  return second;
}

test('a breakdown moves the order to another drone: notice on the open map, gone after a reload', { tag: '@screens' }, async ({ page }) => {
  const second = await breakdownSetup(page, 150); // over a minute after the old takeoff: the two clock times differ
  await page.getByText('Simulate a breakdown').click();
  const notice = page.getByRole('status').filter({ hasText: 'had a problem' });
  await expect(notice).toContainText('Drone DX-03 had a problem');
  await expect(notice).toContainText(/We moved your order to DX-02\. New takeoff: \d{1,2}:\d\d [AP]M \(was \d{1,2}:\d\d [AP]M\)\./);
  await expect(page.getByText('DX-02', { exact: true })).toBeVisible();
  await shot(page, 'fleet-breakdown-moved');
  await page.reload();
  await expect(page.getByText('Your drone')).toBeVisible();
  await expect(page.getByText('had a problem')).toBeHidden();
  expect(second.id).toBeTruthy();
});

test('a breakdown moves the order to another drone at the same time: the notice and the drone row say so', { tag: '@screens' }, async ({ page }) => {
  await breakdownSetup(page, 30); // DX-02 is free before the order's old takeoff: it leaves at the same time
  await page.getByText('Simulate a breakdown').click();
  const notice = page.getByRole('status').filter({ hasText: 'had a problem' });
  await expect(notice).toContainText('Drone DX-03 had a problem');
  await expect(notice).toContainText(/We moved your order to DX-02\. New takeoff: \d{1,2}:\d\d [AP]M\.$/);
  await expect(notice).not.toContainText('was');
  await expect(page.getByText('DX-02', { exact: true })).toBeVisible();
  await shot(page, 'fleet-breakdown-same-time');
});

// #236: the socket's first look is the server's baseline, so a change made just before it (another tab, a webhook) used to be
// announced by nobody. Now every connection's first tick names each order and the page asks once.
test('a breakdown from elsewhere right after the map opens: the new drone and time show without a reload', async ({ page }) => {
  const second = await breakdownSetup(page, 150);
  const polled: string[] = [];
  page.on('request', (r) => /\/tracking$/.test(r.url()) && polled.push(r.url()));
  expect((await page.request.post(`/api/orders/${second.id}/breakdown`)).status()).toBe(200);
  const notice = page.getByRole('status').filter({ hasText: 'had a problem' });
  await expect(notice).toContainText(/We moved your order to DX-02\. New takeoff: \d{1,2}:\d\d [AP]M \(was \d{1,2}:\d\d [AP]M\)\./);
  await expect(page.getByText('DX-02', { exact: true })).toBeVisible();
  await page.waitForTimeout(3_000); // later ticks ask for nothing more
  expect(polled.length).toBeLessThanOrEqual(2); // the first-tick `order` and the breakdown's own, or one for both
});

test('a breakdown with no other free drone: the order waits for the next free one', { tag: '@screens' }, async ({ page }) => {
  await breakdownSetup(page);
  await page.getByText('Simulate a breakdown').click();
  const notice = page.getByRole('status').filter({ hasText: 'had a problem' });
  await expect(notice).toContainText('Drone DX-03 had a problem');
  await expect(notice).toContainText(/Your order will leave with the next free drone at \d{1,2}:\d\d [AP]M\./);
  await shot(page, 'fleet-breakdown-next-free');
});

test('the address-change preview says when no drone is free', { tag: '@screens' }, async ({ page }) => {
  const { cardId } = await newDemo(page);
  const first = await newOrder(page, { cardId }); // takes DX-03
  // Its real flight here lasts about a second (FLIGHT_SCALE), less than the clicks below take on a loaded machine:
  // keep DX-03 busy for minutes, as the other tests do.
  planOrder(first.id, 30, 200);
  const unpaid = await newOrder(page);
  await page.goto('/home');
  await page.getByRole('button', { name: `Pay ${unpaid.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('button', { name: 'Change address' }).click();
  const change = page.getByRole('dialog', { name: 'Delivery address' });
  await change.getByPlaceholder('Enter delivery address').fill('battery');
  await change.getByRole('button', { name: /1 Battery Park Plaza/ }).click();
  const line = change.getByRole('status').filter({ hasText: 'All drones are busy.' });
  await expect(line).toContainText(/Takeoff in about \d+ min\./);
  await shot(page, 'fleet-address-waiting');
});

test('a long wait: hours and minutes, and exact hours', { tag: '@screens' }, async ({ page }) => {
  const { first } = await twoOrders(page);
  // DX-03 is busy for about 65 min / 60 min from now (the plan is a few seconds old when the quote is asked)
  planOrder(first.id, 30, 3870);
  await orderSummary(page);
  await expect(page.getByRole('status').filter({ hasText: 'All drones are busy.' })).toContainText('Takeoff in about 1 h 5 min.');
  await shot(page, 'fleet-order-waiting-long');
  planOrder(first.id, 30, 3540);
  await orderSummary(page);
  await expect(page.getByRole('status').filter({ hasText: 'All drones are busy.' })).toContainText(/Takeoff in about 1 h\./);
});

test('home: a long shop name wraps and the takeoff chip stays', { tag: '@screens' }, async ({ page }) => {
  // The first order keeps DX-03 for minutes (the scaled flight is about a second): the second still waits when the list
  // reloads on the socket's first tick, about a second after home opens.
  const { cardId } = await newDemo(page);
  planOrder((await newOrder(page, { cardId })).id, 30, 200);
  const second = await newOrder(page, { cardId });
  await page.route('**/api/orders', async (route) => {
    const list: { id: string; shop: string }[] = await (await route.fetch()).json();
    await route.fulfill({ json: list.map((o) => (o.id === second.id ? { ...o, shop: 'American Eagle Outfitters Flagship Store on Fifth Avenue' } : o)) });
  });
  await page.goto('/home');
  const card = page.getByRole('article').filter({ hasText: second.trackingNumber });
  await expect(card).toContainText('Flagship Store');
  await expect(card).toContainText(/Leaves \d{1,2}:\d\d [AP]M/);
  await expect(card).toContainText('Waiting for a drone');
  await card.evaluate((e) => e.scrollIntoView({ block: 'start' }));
  await shot(page, 'fleet-home-waiting-long-name');
  await page.unrouteAll({ behavior: 'ignoreErrors' }); // that reload may still be in the route
});
