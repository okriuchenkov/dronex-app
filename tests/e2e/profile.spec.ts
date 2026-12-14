import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

// The mock store lives in memory and resets on reload: move between screens by clicking, not page.goto.
test.beforeEach(async ({ page }) => {
  await loginAs(page);
});

test('profile shows personal data, accounts and cards', async ({ page }) => {
  await page.goto('/profile');
  await expect(page.getByText('Julia Mayer').first()).toBeVisible();
  await expect(page.getByText('julia_mayer@gmail.com')).toBeVisible();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await expect(page.getByText('Disconnected')).toBeVisible();
  await expect(page.getByRole('group', { name: 'visa card ending 0055' })).toBeVisible();
  await expect(page.getByRole('group', { name: 'visa card ending 8668' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Notifications, 1 unread/ })).toBeVisible();
  await shot(page, 'profile');
});

test('edit profile: empty name is an error at the field, new name shows in profile and menu', async ({ page }) => {
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Edit personal information' }).click();
  await expect(page).toHaveURL('/profile/edit');
  const name = page.getByRole('textbox', { name: 'Name' });
  await expect(name).toHaveValue('Julia Mayer');
  await shot(page, 'edit-profile');

  await name.fill('  ');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(name).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Enter your name')).toBeVisible();

  await name.fill('Julia Smith');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText('Julia Smith')).toBeVisible();
  await page.getByRole('button', { name: 'Menu' }).click();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  await expect(menu.getByText('Julia Smith')).toBeVisible();
  // /avatar.png exists and loads (was a broken image before)
  await expect.poll(() => menu.locator('img').evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBeGreaterThan(0);
});

test('remove card is only marked until "Save changes"; leaving without saving removes nothing', async ({ page }) => {
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Edit credit cards' }).click();
  await expect(page).toHaveURL('/profile/cards');
  await expect(page.getByRole('radio', { name: /0055/ })).toBeChecked();
  await shot(page, 'edit-cards');

  await page.getByRole('button', { name: 'Remove card ending 8668' }).click();
  const confirm = page.getByRole('dialog', { name: 'Remove card?' });
  await expect(confirm).toContainText('**** 8668');
  await confirm.getByRole('button', { name: 'Remove' }).click();
  await expect(page.getByText('Will be removed on save')).toBeVisible();
  await expect(page.getByRole('radio', { name: /8668/ })).toBeDisabled();

  await page.goBack(); // leave without saving
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'visa card ending 8668' })).toBeVisible();
});

test('remove all cards, saved with "Save changes", shows "Add credit card"', async ({ page }) => {
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Edit credit cards' }).click();
  for (const last4 of ['0055', '8668']) {
    await page.getByRole('button', { name: `Remove card ending ${last4}` }).click();
    await page.getByRole('dialog', { name: 'Remove card?' }).getByRole('button', { name: 'Remove' }).click();
    await expect(page.getByRole('button', { name: `Keep card ending ${last4}` })).toBeVisible();
  }
  await page.getByRole('button', { name: 'Keep card ending 0055' }).click(); // undo works
  await expect(page.getByRole('button', { name: 'Remove card ending 0055' })).toBeVisible();
  await page.getByRole('button', { name: 'Remove card ending 0055' }).click();
  await page.getByRole('dialog', { name: 'Remove card?' }).getByRole('button', { name: 'Remove' }).click();
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('link', { name: 'Add credit card' })).toBeVisible();
  await shot(page, 'profile-no-cards');
});

test('add card: field errors, then only last4 is kept', async ({ page }) => {
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Add credit card' }).click();
  await expect(page).toHaveURL('/profile/cards/new');
  const sheet = page.getByRole('dialog', { name: 'Add card' });
  await expect(sheet).toBeVisible();
  await expect(page.getByRole('group', { name: 'visa card ending 0055' })).toBeVisible(); // profile behind the sheet has loaded
  await shot(page, 'add-card');

  const holder = sheet.getByRole('textbox', { name: 'Name' });
  const number = sheet.getByRole('textbox', { name: 'Card number' });
  const exp = sheet.getByRole('textbox', { name: 'MM/YY' });
  const cvv = sheet.getByRole('textbox', { name: 'CVV' });
  const submit = sheet.getByRole('button', { name: 'Add card' });
  await expect(number).toHaveAttribute('autocomplete', 'cc-number');
  await expect(number).not.toHaveAttribute('name');
  await expect(cvv).not.toHaveAttribute('name');
  await expect(cvv).toHaveAttribute('inputmode', 'numeric');

  await holder.fill('Julia Mayer');
  await number.fill('4242 4242 4242 4241');
  await exp.fill('12/30');
  await cvv.fill('123');
  await submit.click();
  await expect(number).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText('Check the card number')).toBeVisible();
  await expect(cvv).toHaveValue(''); // CVV is dropped after every submit

  await number.fill('4242 4242 4242 4242');
  await exp.fill('01/20');
  await cvv.fill('123');
  await submit.click();
  await expect(exp).toHaveAttribute('aria-invalid', 'true');
  await expect(number).not.toHaveAttribute('aria-invalid');

  await exp.fill('12/30');
  await cvv.fill('12');
  await submit.click();
  await expect(cvv).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText('CVV must be 3 or 4 digits')).toBeVisible();

  await cvv.fill('123');
  await submit.click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'visa card ending 4242' })).toBeVisible();
  const storage = await page.evaluate(() => JSON.stringify(localStorage));
  for (const secret of ['4242424242424242', '4242 4242', '123']) expect(storage).not.toContain(secret);
  expect(page.url()).not.toContain('4242');
});
