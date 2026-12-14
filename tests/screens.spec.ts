import { expect, test } from '@playwright/test';

// Smoke: every screen renders; screenshots go to test-results/screens/ for comparing with docs/design/.
const screens = [
  { path: '/', text: 'Delivering your mail' },
  { path: '/sign', text: 'Sign In' },
  { path: '/register', text: 'Create account' },
  { path: '/restore', text: 'Restore the Password' },
  { path: '/home', text: 'Expecting payment' },
  { path: '/track', text: 'Live Tracking' },
  { path: '/user', text: 'Personal information' },
];

for (const { path, text } of screens) {
  test(`screen ${path}`, async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(path);
    await expect(page.getByText(text).first()).toBeVisible();
    await page.screenshot({ path: `test-results/screens/${path === '/' ? 'onboarding' : path.slice(1)}.png` });
    expect(errors).toEqual([]);
  });
}

test('sign in leads to home, search filters by tracking number', async ({ page }) => {
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill('julia@example.com');
  await page.getByPlaceholder('Password').fill('test-password');
  await page.getByText('Next').click();
  await expect(page).toHaveURL('/home');

  const search = page.getByPlaceholder('Enter your tracking number');
  await search.fill('fg3456');
  await expect(page.getByText('DXL')).toBeVisible();
  await expect(page.getByText('Colson Patisserie')).toBeHidden();
  await search.fill('');
  await expect(page.getByText('Colson Patisserie')).toBeVisible();
});
