import { expect, test } from '@playwright/test';

import { DEMO_EMAIL, DEMO_PASSWORD, shot, signUp } from '../helpers';

test('onboarding: logo, Get started → /sign, Sign up → /register', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('img', { name: 'DRONEX' })).toBeVisible();
  await expect(page.locator('main')).toHaveAttribute('data-theme', 'dark'); // same look in both themes
  await shot(page, 'onboarding');
  await page.getByRole('link', { name: 'Get started' }).click();
  await expect(page).toHaveURL('/sign');
  await page.goto('/');
  await page.getByRole('link', { name: 'Sign up' }).click();
  await expect(page).toHaveURL('/register');
});

test('sign in as demo: Next disabled until filled, password toggle, then /home with orders', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/sign');
  const next = page.getByRole('button', { name: 'Next', exact: true });
  const email = page.getByPlaceholder('E-mail');
  const password = page.getByPlaceholder('Password');
  await expect(next).toBeDisabled();
  await expect(email).toHaveAttribute('autocomplete', 'email');
  await expect(password).toHaveAttribute('autocomplete', 'current-password');
  await shot(page, 'sign-in');

  await password.fill(DEMO_PASSWORD);
  await expect(next).toBeDisabled();
  await expect(password).toHaveAttribute('type', 'password');
  await page.getByRole('button', { name: 'Show password' }).click();
  await expect(password).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'Hide password' }).click();
  await expect(password).toHaveAttribute('type', 'password');

  await email.fill(DEMO_EMAIL);
  await next.click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByRole('article').first()).toBeVisible();
  expect(JSON.stringify(await page.evaluate(() => ({ ...localStorage })))).not.toContain(DEMO_PASSWORD);
});

test('sign in with a wrong password: one message at the form, stays on /sign', async ({ page }) => {
  // A fresh account, not the demo: failed tries count for 15 minutes against the demo's sign-ins (attempt limit).
  const { email } = await signUp(page);
  await page.context().clearCookies();
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill(email);
  await page.getByPlaceholder('Password').fill('wrong-password');
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.locator('form').getByRole('alert')).toHaveText('Wrong e-mail or password');
  await expect(page).toHaveURL('/sign');
});

test('sign in: after 5 wrong passwords the 6th try is refused by the attempt limit', async ({ page }) => {
  const { email } = await signUp(page); // a fresh account: the limit is per e-mail
  await page.context().clearCookies();
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill(email);
  await page.getByPlaceholder('Password').fill('wrong-password');
  for (const status of [401, 401, 401, 401, 401, 429]) {
    const answer = page.waitForResponse((r) => r.url().endsWith('/api/auth/login'));
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    expect((await answer).status()).toBe(status);
  }
  await expect(page.locator('form').getByRole('alert')).toHaveText('Too many attempts. Try again in 15 minutes.');
  await expect(page).toHaveURL('/sign');
});

test('register: API field error shown at the field, then /home with the empty state', { tag: '@screens' }, async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  await page.goto('/register');
  await expect(page.getByRole('heading', { name: 'Create account' })).toBeVisible();
  await expect(page.getByPlaceholder('Password')).toHaveAttribute('autocomplete', 'new-password');
  await shot(page, 'create-account');
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await page.getByPlaceholder('Name').fill('Julia');
  await page.getByPlaceholder('E-mail').fill(`e2e-${crypto.randomUUID()}@example.com`);
  await expect(next).toBeDisabled();
  await page.getByPlaceholder('Password').fill('test-password');
  const name = page.getByPlaceholder('Name');
  await name.fill('   '); // passes the "filled" check, rejected by register() with field 'name'
  await next.click();
  await expect(page.getByText('Enter your name')).toBeVisible();
  await expect(name).toHaveAttribute('aria-invalid', 'true');
  expect(pageErrors).toEqual([]); // no unhandled rejection
  await name.fill('Julia');
  await next.click();
  await expect(page).toHaveURL('/home');
  for (const empty of ['All paid', 'No active deliveries', 'No deliveries yet']) await expect(page.getByText(empty)).toBeVisible();
  await expect(page.getByRole('article')).toHaveCount(0);
  await shot(page, 'home-new-user');
});

test('Log in / Sign up switch screens, Forgot password → restore → Return', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/sign');
  await page.getByRole('link', { name: 'Sign up' }).click();
  await expect(page).toHaveURL('/register');
  await page.getByRole('link', { name: 'Log in' }).click();
  await expect(page).toHaveURL('/sign');
  await page.getByRole('link', { name: 'Forgot password?' }).click();
  await expect(page).toHaveURL('/restore');
  await shot(page, 'restore-password');

  const email = page.getByPlaceholder('E-mail');
  await expect(page.getByRole('button', { name: 'Send' })).toBeDisabled();
  await email.fill('julia');
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByText('Enter a valid e-mail')).toBeVisible();
  await email.fill('julia@example.com');
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByText('Check your e-mail')).toBeVisible();
  await shot(page, 'restore-password-sent');
  await page.getByRole('link', { name: 'Return' }).click();
  await expect(page).toHaveURL('/sign');
});

test('social buttons are visual only', async ({ page }) => {
  await page.goto('/sign');
  for (const name of ['Facebook', 'Google']) {
    await expect(page.getByRole('button', { name })).toHaveAttribute('aria-disabled', 'true');
  }
});
