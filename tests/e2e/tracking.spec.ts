import { expect, test } from '@playwright/test';

import { DELIVERY_TIMEOUT, demoOrderId, loginAs, newCard, newOrder, shot, signUp } from '../helpers';

test('live tracking of a demo order in flight: details, steps from the server', { tag: '@screens' }, async ({ page }) => {
  const mapbox: string[] = []; // without a token mapbox-gl is not even downloaded
  page.on('request', (r) => /mapbox/i.test(r.url()) && mapbox.push(r.url()));
  await loginAs(page);
  await page.goto(`/track/${await demoOrderId(page, 'FG345633445PN')}`);
  await expect(page.getByRole('heading', { name: 'Live tracking' })).toBeVisible();
  await expect(page.getByText('New York, 34, Worth St.')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Delivery status' }).getByText('Estimated time', { exact: true })).toBeVisible();
  await expect(page.getByText('Map is unavailable')).toBeVisible(); // no token in tests
  await expect(page.locator('[aria-current="step"]')).toBeVisible();
  await shot(page, 'tracking');

  await page.getByRole('button', { name: 'Delivery steps' }).click();
  await expect(page.getByRole('listitem')).toHaveText([/Delivered/, /Arriving/, /Sent/, /Accepted/]);
  await shot(page, 'tracking-steps');
  expect(mapbox).toEqual([]);
});

test('a failed first tracking request is retried: the screen comes up instead of an endless spinner', async ({ page }) => {
  await loginAs(page);
  // the first two tracking requests fail (under `next dev` React mounts the page twice and both subscriptions get a 503; the one subscription of the built app gets both); counted, not timed:
  // a slow machine loads the page later than any time window
  const id = await demoOrderId(page, 'FG345633445PN');
  let failed = 0;
  await page.route('**/api/orders/*/tracking', (route) => failed < 2
    ? (failed++, route.fulfill({ status: 503, contentType: 'application/json', body: '{"message":"Down"}' }))
    : route.continue());
  await page.goto(`/track/${id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible({ timeout: 10_000 });
  expect(failed).toBe(2); // the screen came up on a retry, not on the first request
});

test('a new paid order flies to Delivered (FLIGHT_SCALE) and lands in the home history', async ({ page }) => {
  test.slow(); // 30 s before departure
  await signUp(page);
  const order = await newOrder(page, { cardId: (await newCard(page)).id });
  await page.goto(`/track/${order.id}`);
  await expect(page.locator('[aria-current="step"]')).toContainText('Delivered', { timeout: DELIVERY_TIMEOUT });
  await page.getByRole('button', { name: 'Delivery steps' }).click();
  for (const step of await page.getByRole('listitem').all()) await expect(step).toContainText(/\d:\d\d [AP]M/); // every stage has its time
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.locator('section').filter({ has: page.getByRole('heading', { name: 'Tracking history' }) }).getByText(order.trackingNumber)).toBeVisible();
});

test("someone else's order by a direct link: Order not found, none of its data", { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const theirs = await newOrder(page, { cardId: (await newCard(page)).id });
  await signUp(page); // the cookie now belongs to another user
  await page.goto(`/track/${theirs.id}`);
  await expect(page.getByText('Order not found')).toBeVisible();
  await expect(page.getByText('Worth St')).toHaveCount(0);
  await expect(page.getByText('Estimated time')).toHaveCount(0);
  await shot(page, 'track-not-found');
});

test('an unpaid order has nothing to track yet', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Not paid yet')).toBeVisible();
  await shot(page, 'track-not-paid');
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
});

test('unknown order shows a message and a way back', async ({ page }) => {
  await loginAs(page);
  await page.goto('/track/unknown');
  await expect(page.getByText('Order not found')).toBeVisible();
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
});
