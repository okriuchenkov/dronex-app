import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test.beforeEach(async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
});

test('bell shows unread count and links to notifications', async ({ page }) => {
  await expect(page.getByRole('link', { name: /Notifications/ })).toContainText('1');
});

test('menu: profile, theme switch persists, Esc closes and returns focus', async ({ page }) => {
  const menuButton = page.getByRole('button', { name: 'Menu' });
  await menuButton.click();
  await expect(page.getByText('Julia Mayer')).toBeVisible();
  await expect(page.getByText('New York City')).toBeVisible();
  await shot(page, 'menu');

  const html = page.locator('html');
  const before = await html.getAttribute('data-theme');
  await page.getByRole('switch', { name: 'Dark theme' }).click();
  await expect(html).not.toHaveAttribute('data-theme', before!);
  const after = await html.getAttribute('data-theme');
  await page.reload();
  await expect(html).toHaveAttribute('data-theme', after!);
  await menuButton.click();
  await page.getByRole('switch', { name: 'Dark theme' }).click();
  await expect(html).toHaveAttribute('data-theme', before!);

  await page.keyboard.press('Escape');
  await expect(page.getByRole('link', { name: 'Home page' })).toBeHidden();
  await expect(menuButton).toBeFocused();
});

test('log out clears the session and leads to /sign', async ({ page }) => {
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  // loginAs re-seeds the session on every load, so check the storage; redirect is covered in session.spec.ts.
  expect(await page.evaluate(() => localStorage.getItem('dronex.session'))).toBeNull();
});

test('tab bar navigates to promo and profile', async ({ page }) => {
  const tabs = page.getByRole('navigation', { name: 'Main' });
  await tabs.getByRole('link', { name: 'Profile' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(tabs.getByRole('link', { name: 'Profile' })).toHaveAttribute('aria-current', 'page');
  await tabs.getByRole('link', { name: 'Promo' }).click();
  await expect(page).toHaveURL('/promo');
  await page.goto('/home');
  await expect(page.getByRole('link', { name: /Notifications/ })).toContainText('1');
  await shot(page, 'home-tabbar');
});
