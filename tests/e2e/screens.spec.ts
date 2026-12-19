import { expect, test } from '@playwright/test';

import { DEMO_EMAIL, DEMO_PASSWORD, demoOrderId, loginAs, shot } from '../helpers';

// Smoke: every route renders its data (from the real API, as Julia) (texts below appear only after loading) without page errors; screenshots go to test-results/screens/route-*.png
// for comparing with docs/design/.
const screens = [
  { path: '/', text: 'Delivering your mail' },
  { path: '/sign', text: 'Sign In' },
  { path: '/register', text: 'Create account' },
  { path: '/restore', text: 'Restore the Password' },
  { path: '/home', text: 'Expecting payment', session: true },
  { path: '/track/FG345633445PN', text: 'Estimated time', session: true }, // tracking number → the order's id below
  { path: '/history', text: 'Pet Supplies Plus', session: true },
  { path: '/notifications', text: 'Your Shipping Delivered', session: true },
  { path: '/promo', text: 'DXL', session: true },
  { path: '/profile', text: '0055', session: true },
  { path: '/profile/edit', text: 'Personal information', session: true },
  { path: '/profile/cards', text: '**** 0055', session: true },
  { path: '/profile/cards/new', text: 'julia_mayer@gmail.com', session: true },
  { path: '/catalog', text: 'Catalog', session: true },
  { path: '/cart', text: 'Your cart is empty', session: true },
  { path: '/settings', text: 'Dark theme', session: true },
  { path: '/language', text: 'English', session: true },
  { path: '/support', text: 'Support', session: true },
  { path: '/design-system', text: 'Icons' },
];

for (const { path, text, session } of screens) {
  test(`screen ${path}`, { tag: '@screens' }, async ({ page }) => {
    if (session) await loginAs(page);
    await page.route('**/api/notices/read', (route) => route.fulfill({ status: 204 })); // opening /notifications must not read the shared demo's notice
    await page.clock.install({ time: new Date('2026-06-01T10:00:00') }); // flows normally; fixed start keeps times on the screenshots stable
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => { if (/content security policy/i.test(m.text())) errors.push(m.text()); }); // CSP violations
    await page.goto(path.startsWith('/track/') ? `/track/${await demoOrderId(page, path.slice(7))}` : path);
    await expect(page.getByText(text).first()).toBeVisible();
    // data loaded, not a spinner (the design system shows one on purpose)
    if (path !== '/design-system') await expect(page.getByRole('status', { name: 'Loading' })).toHaveCount(0);
    await shot(page, `route-${path === '/' ? 'onboarding' : path.slice(1).replaceAll('/', '-').replace(/-FG.*/, '')}`);
    expect(errors).toEqual([]);
  });
}

test('sign in leads to home, search filters by tracking number', async ({ page }) => {
  await page.goto('/sign');
  await page.getByPlaceholder('E-mail').fill(DEMO_EMAIL);
  await page.getByPlaceholder('Password').fill(DEMO_PASSWORD);
  await page.getByText('Next').click();
  await expect(page).toHaveURL('/home');

  const search = page.getByPlaceholder('Enter your tracking number');
  await search.fill('fg3456');
  await expect(page.getByText('DXL')).toBeVisible();
  await expect(page.getByText('Colson Patisserie')).toBeHidden();
  await search.fill('');
  await expect(page.getByText('Colson Patisserie')).toBeVisible();
});
