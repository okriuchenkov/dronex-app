import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test('menu leads to the AI chat placeholder with a disabled input', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('link', { name: 'Support' }).click();
  await expect(page).toHaveURL('/support');
  await expect(page.getByRole('heading', { name: 'AI assistant is coming soon' })).toBeVisible();
  await expect(page.getByText('Where is my parcel right now?')).toBeVisible();
  const input = page.getByPlaceholder('Ask me anything…');
  await expect(input).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Send' })).toBeDisabled();
  await shot(page, 'support');
});

test('rate us: pick stars with the keyboard, submit, thank you, reopen shows the saved rating, Esc closes', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await expect(page.getByRole('button', { name: 'Pay FD554385773PW' })).toBeVisible(); // home list under the dialog has loaded
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Rate Us' }).click();
  const dialog = page.getByRole('dialog', { name: 'Rate Us' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Submit' })).toBeDisabled();
  await dialog.getByRole('radio', { name: '1 star' }).focus();
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight');
  await expect(dialog.getByRole('radio', { name: '4 stars' })).toBeChecked();
  await expect(dialog.getByText('Very good')).toBeVisible();
  await shot(page, 'rate-us');
  await dialog.getByRole('button', { name: 'Submit' }).click();
  await expect(dialog.getByText('Thank you!')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Close', exact: true })).toBeFocused();
  expect(await page.evaluate(() => localStorage.getItem('dronex.rating'))).toBe('4');
  await shot(page, 'rate-us-thanks');
  await dialog.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: 'Menu' })).toBeFocused();

  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Rate Us' }).click();
  await expect(dialog.getByRole('radio', { name: '4 stars' })).toBeChecked();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: 'Menu' })).toBeFocused();
});
