import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test('live tracking: details, steps, drone arrives, order lands in history', async ({ page }) => {
  const mapbox: string[] = []; // without a token mapbox-gl is not even downloaded
  page.on('request', (r) => /mapbox/i.test(r.url()) && mapbox.push(r.url()));
  await loginAs(page);
  await page.clock.install({ time: new Date('2026-06-01T10:00:00') }); // same stage times on the screenshots every run
  await page.goto('/track/order-2');
  await expect(page.getByRole('heading', { name: 'Live tracking' })).toBeVisible();
  await expect(page.getByText('New York, 34, Worth St.')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Delivery status' }).getByText('Estimated time')).toBeVisible();
  await expect(page.getByText('Map is unavailable')).toBeVisible(); // no token in tests
  const current = page.locator('[aria-current="step"]');
  await expect(current).toBeVisible();
  await shot(page, 'tracking');

  await page.getByRole('button', { name: 'Delivery steps' }).click();
  const steps = page.getByRole('listitem');
  await expect(steps).toHaveText([/Delivered/, /Arriving/, /Sent/, /Accepted/]);
  await shot(page, 'tracking-steps');

  await expect(current).toContainText('Delivered', { timeout: 6000 });
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.locator('section').filter({ has: page.getByRole('heading', { name: 'Tracking history' }) }).getByText('DXL')).toBeVisible();
  expect(mapbox).toEqual([]);
});

test('unknown order shows a message and a way back', async ({ page }) => {
  await loginAs(page);
  await page.goto('/track/unknown');
  await expect(page.getByText('Order not found')).toBeVisible();
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
});
