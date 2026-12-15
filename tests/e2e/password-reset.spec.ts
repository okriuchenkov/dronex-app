import { expect, test, type Page } from '@playwright/test';

import { readMail, shot, signUp } from '../helpers';

// Asks for a link for a fresh user (signed out first) and returns the path of the link from the letter (with #token=).
async function requestLink(page: Page, email: string): Promise<string> {
  await page.request.post('/api/auth/logout');
  await page.goto('/restore');
  await page.getByPlaceholder('E-mail').fill(email);
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByText('Check your e-mail')).toBeVisible();
  const { text } = await readMail(email);
  const url = new URL(/https?:\/\/\S+\/restore\/new#token=\S+/.exec(text)![0]);
  return url.pathname + url.hash;
}

test('reset password by e-mail link', async ({ page }) => {
  const user = await signUp(page);
  const link = await requestLink(page, user.email);
  const referrer = page.waitForResponse((r) => r.url().includes('/restore/new') && r.request().resourceType() === 'document');
  await page.goto(link);
  expect((await referrer).headers()['referrer-policy']).toBe('no-referrer');
  const field = page.getByPlaceholder('New password');
  await expect(field).toHaveAttribute('autocomplete', 'new-password');
  await expect(page).toHaveURL('/restore/new'); // the token is gone from the address bar: no #token, no ?token
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  await shot(page, 'new-password');
  await field.fill('short');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Password must be at least 8 characters')).toBeVisible();
  await shot(page, 'new-password-error');
  await field.fill('brand-new-password');
  await page.getByRole('button', { name: 'Save' }).click(); // the same link still works after the 422
  await expect(page).toHaveURL('/home');

  await page.request.post('/api/auth/logout');
  const login = (password: string) => page.request.post('/api/auth/login', { data: { email: user.email, password } });
  expect((await login(user.password)).status()).toBe(401);
  expect((await login('brand-new-password')).status()).toBe(200);
});

test('old ?token= link still works', async ({ page }) => {
  const user = await signUp(page);
  const link = (await requestLink(page, user.email)).replace('#', '?'); // letters sent before M3
  await page.goto(link);
  await expect(page).toHaveURL('/restore/new');
  await page.getByPlaceholder('New password').fill('brand-new-password');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page).toHaveURL('/home');
});

test('used link shows invalid state', async ({ page }) => {
  const user = await signUp(page);
  const link = await requestLink(page, user.email);
  await page.goto(link);
  await page.getByPlaceholder('New password').fill('brand-new-password');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page).toHaveURL('/home');
  await page.request.post('/api/auth/logout');
  await page.goto(link);
  await page.getByPlaceholder('New password').fill('another-password');
  await page.getByRole('button', { name: 'Save' }).click(); // the server tells the link is used
  await expect(page.getByText('This link is invalid or expired')).toBeVisible();
  await expect(page.getByPlaceholder('New password')).toHaveCount(0);
  await shot(page, 'new-password-invalid');
  await page.getByRole('link', { name: 'Request a new link' }).click();
  await expect(page).toHaveURL('/restore');
});

test('no token shows invalid state', async ({ page }) => {
  await page.goto('/restore/new');
  await expect(page.getByText('This link is invalid or expired')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Request a new link' })).toHaveAttribute('href', '/restore');
});
