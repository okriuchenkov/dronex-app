import { expect, test, type Page } from '@playwright/test';

import { DEMO_EMAIL, DEMO_PASSWORD, loginAs, silentSocket } from '../helpers';

for (const path of ['/home', '/profile']) {
  test(`${path} without session goes to /sign`, async ({ page }) => {
    await page.goto(path);
    await expect(page).toHaveURL('/sign');
  });
}

test('/sign with session goes to /home', async ({ page }) => {
  await loginAs(page);
  await page.goto('/sign');
  await expect(page).toHaveURL('/home');
});

test('session lives only in an HttpOnly cookie; log out closes access', async ({ page }) => {
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill(DEMO_EMAIL);
  await page.getByPlaceholder('Password').fill(DEMO_PASSWORD);
  await page.getByText('Next').click();
  await expect(page).toHaveURL('/home');
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  expect(stored).not.toContain(DEMO_EMAIL);
  expect(stored).not.toContain(DEMO_PASSWORD);
  const [cookie] = await page.context().cookies();
  expect(cookie).toMatchObject({ name: 'dronex_session', httpOnly: true, sameSite: 'Lax' });
  expect(await page.evaluate(() => document.cookie)).toBe('');

  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByText('Log out').click();
  await expect(page).toHaveURL('/sign');
  await page.goto('/home');
  await expect(page).toHaveURL('/sign');
});

// Review Focus 4: the session is gone mid-work (expired or cookie deleted) → the next request leads to /sign, no broken screen.
// The cookie is deleted only after RequireSession's check for the current screen has answered: otherwise that check
// itself gets the 401 and the test never reaches its own request.
const sessionChecked = (page: Page) => page.waitForResponse((r) => r.url().endsWith('/api/auth/session') && r.ok());
const actions = {
  'tab to another screen': async (page: Page) => {
    await page.context().clearCookies();
    await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Profile' }).click();
  },
  'button with a request (Clear all)': async (page: Page) => {
    await page.route('**/api/notices/read', (route) => route.fulfill({ status: 204 })); // the shared demo's notice stays unread
    const checked = sessionChecked(page);
    await page.getByRole('link', { name: /Notifications/ }).click();
    await expect(page).toHaveURL('/notifications');
    await checked;
    await expect(page.getByRole('button', { name: 'Clear all' })).toBeVisible();
    await page.context().clearCookies();
    await page.getByRole('button', { name: 'Clear all' }).click();
  },
};
for (const [name, act] of Object.entries(actions)) {
  test(`cookie deleted mid-session, ${name} → /sign`, async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await loginAs(page);
    await silentSocket(page); // else the first-tick refetch gets the 401 before the action's own request
    const checked = sessionChecked(page);
    await page.goto('/home');
    await checked;
    await expect(page.getByRole('article').first()).toBeVisible();
    await act(page); // deletes the cookie, then makes a request

    await expect(page).toHaveURL('/sign');
    await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
    expect(errors).toEqual([]);
  });
}
