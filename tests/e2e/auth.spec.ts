import { expect, test } from '@playwright/test';

import { shot } from '../helpers';

test('onboarding: logo, Get started → /sign, Sign up → /register', async ({ page }) => {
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

test('sign in: Next disabled until filled, password toggle, then /home', async ({ page }) => {
  await page.goto('/sign');
  const next = page.getByRole('button', { name: 'Next' });
  const email = page.getByPlaceholder('E-mail');
  const password = page.getByPlaceholder('Password');
  await expect(next).toBeDisabled();
  await expect(email).toHaveAttribute('autocomplete', 'email');
  await expect(password).toHaveAttribute('autocomplete', 'current-password');
  await shot(page, 'sign-in');

  await password.fill('test-password');
  await expect(next).toBeDisabled();
  await expect(password).toHaveAttribute('type', 'password');
  await page.getByRole('button', { name: 'Show password' }).click();
  await expect(password).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'Hide password' }).click();
  await expect(password).toHaveAttribute('type', 'password');

  await email.fill('julia@example.com');
  await next.click();
  await expect(page).toHaveURL('/home');
  expect(JSON.stringify(await page.evaluate(() => ({ ...localStorage })))).not.toContain('test-password');
});

test('register: API field error shown at the field, then /home', async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));
  await page.goto('/register');
  await expect(page.getByRole('heading', { name: 'Create account' })).toBeVisible();
  await expect(page.getByPlaceholder('Password')).toHaveAttribute('autocomplete', 'new-password');
  await shot(page, 'create-account');
  const next = page.getByRole('button', { name: 'Next' });
  await page.getByPlaceholder('Name').fill('Julia');
  await page.getByPlaceholder('E-mail').fill('julia@example.com');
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
});

test('Log in / Sign up switch screens, Forgot password → restore → Return', async ({ page }) => {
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
