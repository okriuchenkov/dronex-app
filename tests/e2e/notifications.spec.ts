import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test('bell leads to notifications; clear all empties the list and the badge; back leads home', async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await page.getByRole('link', { name: /Notifications/ }).click();
  await expect(page).toHaveURL('/notifications');
  await expect(page.getByRole('heading', { name: 'Notifications' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Recent' })).toBeVisible();
  const cards = page.getByRole('listitem');
  await expect(cards).toHaveCount(5);
  await expect(cards.first()).toContainText('Your Shipping Delivered');
  await expect(cards.first()).toContainText('1:15 PM');
  await expect(cards.first()).toContainText('PS774512093US'); // a delivered order, stamped with its delivery time
  await expect(page.getByRole('img', { name: 'Unread' })).toHaveCount(1);
  // title fits one line (a wrapped one would be ~2x taller)
  expect((await cards.first().locator('p').first().boundingBox())!.height).toBeLessThan(25);
  await shot(page, 'notifications');

  await page.getByRole('button', { name: 'Clear all' }).click();
  await expect(page.getByText('No notifications')).toBeVisible();
  await shot(page, 'notifications-empty');

  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByRole('link', { name: 'Notifications, 0 unread' })).toBeVisible();
});
