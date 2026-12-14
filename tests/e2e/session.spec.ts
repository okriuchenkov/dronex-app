import { expect, test } from '@playwright/test';

import { loginAs } from '../helpers';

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

test('sign in stores session without password, log out closes access', async ({ page }) => {
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill('julia@example.com');
  await page.getByPlaceholder('Password').fill('test-password');
  await page.getByText('Next').click();
  await expect(page).toHaveURL('/home');
  const stored = await page.evaluate(() => JSON.stringify(localStorage));
  expect(stored).toContain('julia@example.com');
  expect(stored).not.toContain('test-password');

  await page.getByAltText('Menu Icon').click(); // legacy header; Task 5 makes it a button
  await page.getByText('Log out').click();
  await expect(page).toHaveURL('/sign');
  await page.goto('/home');
  await expect(page).toHaveURL('/sign');
});
