import { expect, test } from '@playwright/test';

import { loginAs, shot } from '../helpers';

// On a wide screen the field around the phone column is dark in both themes; the column follows the theme.
test.use({ viewport: { width: 1024, height: 768 } });

test('wide screen: dark field around the column', async ({ page }, info) => {
  const column = info.project.name === 'light' ? 'rgb(255, 255, 255)' : 'rgb(16, 16, 16)';
  const check = async () => {
    const c = await page.evaluate(() => {
      const r = document.body.getBoundingClientRect();
      return {
        html: getComputedStyle(document.documentElement).backgroundColor,
        body: getComputedStyle(document.body).backgroundColor,
        width: r.width, top: r.top, bottom: r.bottom, vh: innerHeight,
      };
    });
    expect(c.html).toBe('rgb(16, 16, 16)');
    expect(c.body).toBe(column);
    expect(c.width).toBe(430);
    expect(c.top).toBe(0);
    expect(c.bottom).toBeGreaterThanOrEqual(c.vh);
  };
  await page.goto('/sign');
  await expect(page.getByText('Sign In').first()).toBeVisible();
  await check();
  await shot(page, 'wide-sign');
  await loginAs(page);
  await page.goto('/home');
  await expect(page.getByText('Expecting payment')).toBeVisible();
  await check();
  await shot(page, 'wide-home');
  await page.goto('/profile/cards/new');
  await expect(page.getByRole('dialog', { name: 'Add card' })).toBeVisible();
  await shot(page, 'wide-profile-sheet');
});
