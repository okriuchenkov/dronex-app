import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

test('settings: language search, select, persist; theme syncs with the menu', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page).toHaveURL('/settings');
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();
  const lang = page.getByRole('link', { name: /Language/ });
  await expect(lang).toContainText('English');
  expect((await lang.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  await shot(page, 'settings');

  await lang.click();
  await expect(page).toHaveURL('/language');
  await expect(page.getByRole('radio', { name: 'English' })).toBeChecked();
  await expect(page.getByRole('radio')).toHaveCount(10);
  await shot(page, 'language');

  await page.getByRole('searchbox', { name: 'Search language' }).fill('xyz');
  await expect(page.getByText('Nothing found')).toBeVisible();
  await page.getByRole('searchbox', { name: 'Search language' }).fill('deu');
  await expect(page.getByRole('radio')).toHaveCount(1);
  await page.getByText('Deutsch').click();
  await expect(page.getByRole('radio', { name: 'Deutsch' })).toBeChecked();
  expect(await page.evaluate(() => localStorage.getItem('dronex.language'))).toBe('de');
  await page.getByRole('searchbox', { name: 'Search language' }).fill('');
  await shot(page, 'language-selected');

  // radiogroup: arrows move the selection
  await page.getByRole('radio', { name: 'Deutsch' }).focus();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('radio', { name: 'Sweden' })).toBeChecked();
  await page.getByRole('radio', { name: 'Deutsch' }).check();

  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/settings');
  await expect(page.getByRole('link', { name: /Language/ })).toContainText('Deutsch');
  await page.reload();
  await expect(page.getByRole('link', { name: /Language/ })).toContainText('Deutsch');
  await expect(page.getByRole('heading', { name: 'Settings' })).toContainText('Settings'); // UI stays English

  const dark = page.getByRole('switch', { name: 'Dark theme' });
  const before = await dark.isChecked();
  await dark.setChecked(!before);
  await expect(page.locator('html')).toHaveAttribute('data-theme', before ? 'light' : 'dark');
  await page.getByRole('button', { name: 'Menu' }).click();
  const menuSwitch = page.getByRole('dialog').getByRole('switch', { name: 'Dark theme' });
  await expect(menuSwitch).toHaveJSProperty('checked', !before);

  // reverse direction: toggle in the menu on top of /settings -> page switch follows
  await menuSwitch.setChecked(before);
  await expect(page.locator('html')).toHaveAttribute('data-theme', before ? 'dark' : 'light');
  await expect(page.getByRole('list').getByRole('switch', { name: 'Dark theme' })).toHaveJSProperty('checked', before);
});
