import { expect, test } from '@playwright/test';

import { orders } from '@/api/fixtures/orders';
import { user } from '@/api/fixtures/user';

import { DEMO_PASSWORD, shot } from '../helpers';

// The whole M1 path in one session. Only clicks after the first load: a reload would reset the in-memory mocks.
// Fake clock from a fixed start (flows normally until we jump it): the flight ends without real waiting and the
// stage times on the screenshots are the same every run; no Mapbox token, so no map network.
const order = orders.find((o) => o.status === 'awaiting_payment')!;

test('journey: onboarding → sign in → search → pay → track to Delivered → history → profile → log out → register → add card → theme → log out', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const section = (name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

  await page.clock.install({ time: new Date('2026-06-01T10:00:00') });
  await page.goto('/');
  await shot(page, 'journey-01-onboarding');
  await page.getByRole('link', { name: 'Get started' }).click();

  await expect(page).toHaveURL('/sign');
  await page.getByPlaceholder('E-mail').fill(user.email);
  await page.getByPlaceholder('Password').fill(DEMO_PASSWORD);
  await shot(page, 'journey-02-sign-in');
  await page.getByRole('button', { name: 'Next' }).click();

  await expect(page).toHaveURL('/home');
  await page.getByPlaceholder('Enter your tracking number').fill(order.trackingNumber);
  await expect(page.getByRole('article')).toHaveCount(1);
  await shot(page, 'journey-03-search');

  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet.getByText(/Credit card: \*{4}/)).toBeVisible(); // cards loaded, as in 12-payment
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  const pay = sheet.locator('button[type=submit]');
  await expect(pay).toBeEnabled();
  await shot(page, 'journey-04-payment');
  await pay.click();
  await expect(sheet).toBeHidden();
  await expect(section('Current activity').getByText(order.shop)).toBeVisible();
  await shot(page, 'journey-05-paid');

  await page.getByRole('button', { name: `Track ${order.trackingNumber}` }).click();
  await expect(page).toHaveURL(`/track/${order.id}`);
  const current = page.locator('[aria-current="step"]');
  await expect(current).toBeVisible();
  await shot(page, 'journey-06-tracking');
  await page.clock.fastForward(5000); // past NEXT_PUBLIC_TRACKING_DURATION_MS (4 s in playwright.config)
  await expect(current).toContainText('Delivered');
  await page.getByRole('button', { name: 'Delivery steps' }).click();
  await shot(page, 'journey-07-delivered');

  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await section('Tracking history').getByRole('link', { name: 'Show all' }).click();
  await expect(page).toHaveURL('/history');
  await page.getByPlaceholder('Search by number or store').fill(order.trackingNumber);
  await expect(page.getByText(order.trackingNumber)).toBeVisible();
  await shot(page, 'journey-08-history');

  await page.getByRole('link', { name: 'Back' }).click();
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Profile' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText(user.name).first()).toBeVisible();
  await shot(page, 'journey-09-profile');

  // The demo is shared by every test and both projects: it is only read. A new account (registered through the form)
  // adds the card, so Julia's cards stay exactly as seeded.
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  await page.getByRole('link', { name: 'Sign up' }).click();
  await expect(page).toHaveURL('/register');
  await page.getByPlaceholder('Name').fill('Jane Doe');
  await page.getByPlaceholder('E-mail').fill(`e2e-${crypto.randomUUID()}@example.com`);
  await page.getByPlaceholder('Password').fill('e2e-password');
  await shot(page, 'journey-10-register');
  await page.getByRole('button', { name: 'Next' }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByText('No active deliveries')).toBeVisible();

  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Profile' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText('Jane Doe')).toBeVisible();
  await page.getByRole('link', { name: 'Add credit card' }).click();
  const add = page.getByRole('dialog', { name: 'Add card' });
  await add.getByRole('textbox', { name: 'Name' }).fill('Jane Doe');
  await add.getByRole('textbox', { name: 'Card number' }).fill('5555 5555 5555 4444'); // test number, Mastercard
  await add.getByRole('textbox', { name: 'MM/YY' }).fill('12/30');
  await add.getByRole('textbox', { name: 'CVV' }).fill('123');
  await shot(page, 'journey-11-add-card');
  await add.getByRole('button', { name: 'Add card' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'mastercard card ending 4444' })).toBeVisible();
  await shot(page, 'journey-12-card-added');

  const html = page.locator('html');
  const before = await html.getAttribute('data-theme');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('switch', { name: 'Dark theme' }).click();
  await expect(html).not.toHaveAttribute('data-theme', before!);
  await shot(page, 'journey-13-theme');

  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  expect(await page.context().cookies()).toEqual([]);
  await shot(page, 'journey-14-logged-out');
  expect(errors).toEqual([]);
});
