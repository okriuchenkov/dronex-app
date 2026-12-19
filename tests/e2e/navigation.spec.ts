import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test.beforeEach(async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
});

test('bell shows unread count and links to notifications', async ({ page }) => {
  await expect(page.getByRole('link', { name: /Notifications/ })).toContainText('1');
});

test('bell shows no count until the answer arrives', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route('**/api/notices/unread-count', async (route) => (await held, route.continue()));
  await page.reload();
  await expect(page.getByRole('link', { name: 'Notifications', exact: true })).toBeVisible(); // not "0 unread"
  release();
  await expect(page.getByRole('link', { name: 'Notifications, 1 unread' })).toBeVisible();
});

test('menu: profile, theme switch persists, Esc closes and returns focus', { tag: '@screens' }, async ({ page }) => {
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
  expect(await page.context().cookies()).toEqual([]); // the server cleared the session cookie
  await page.goto('/home');
  await expect(page).toHaveURL('/sign');
});

test('log out failing on the server: error in the menu, still signed in; retry logs out', { tag: '@screens' }, async ({ page }) => {
  await page.route('**/api/auth/logout', (r) => r.fulfill({ status: 500, json: { message: 'Internal error', field: null } }));
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page.getByRole('dialog', { name: 'Menu' }).getByRole('alert')).toHaveText('Couldn’t log out. Try again.');
  await expect(page).toHaveURL('/home');
  expect(await page.context().cookies()).toHaveLength(1);
  await shot(page, 'menu-logout-error');

  await page.unroute('**/api/auth/logout');
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  expect(await page.context().cookies()).toEqual([]);
});

test('tab bar navigates to promo and profile', { tag: '@screens' }, async ({ page }) => {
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
