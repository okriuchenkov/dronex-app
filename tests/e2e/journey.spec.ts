import { expect, test } from '@playwright/test';

import { newCard, newOrder, shot, signUp } from '../helpers';

// The whole path in one session for a fresh user (the shared demo is not changed here): a card and an order come from the
// API, then sign in through the form. Real clock: the server decides when the flight (FLIGHT_SCALE: seconds) ends.
test('journey: onboarding → sign in → search → pay → track to Delivered → history → profile → add card → theme → log out', async ({ page }) => {
  test.slow(); // the whole path against the real API: sign-ins (Argon2), payment, a flight
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const section = (name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

  const user = { ...(await signUp(page)), name: 'E2E User' };
  await newCard(page);
  const order = await newOrder(page);
  await page.context().clearCookies();

  await page.goto('/');
  await shot(page, 'journey-01-onboarding');
  await page.getByRole('link', { name: 'Get started' }).click();

  await expect(page).toHaveURL('/sign');
  await page.getByPlaceholder('E-mail').fill(user.email);
  await page.getByPlaceholder('Password').fill(user.password);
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
  await expect(page.getByRole('button', { name: `Pay ${order.trackingNumber}` })).toHaveCount(0); // the search still shows only this order
  await shot(page, 'journey-05-paid');

  // in flight for about a second, then delivered: Track or Details, both open the tracking screen
  await page.getByRole('button', { name: new RegExp(`(Track|Details) ${order.trackingNumber}`) }).click();
  await expect(page).toHaveURL(`/track/${order.id}`);
  const current = page.locator('[aria-current="step"]');
  await expect(current).toBeVisible();
  await shot(page, 'journey-06-tracking');
  await expect(current).toContainText('Delivered', { timeout: 10_000 });
  await page.getByRole('button', { name: 'Delivery steps' }).click();
  await shot(page, 'journey-07-delivered');

  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await expect(section('Tracking history').getByText(order.trackingNumber)).toBeVisible();
  await section('Tracking history').getByRole('link', { name: 'Show all' }).click();
  await expect(page).toHaveURL('/history');
  // ponytail: /history is still on the mocks (empty for a new account); Task 12 moves it to the API and searches the order here
  await expect(page.getByPlaceholder('Search by number or store')).toBeVisible();
  await shot(page, 'journey-08-history');

  await page.getByRole('link', { name: 'Back' }).click();
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Profile' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText(user.name).first()).toBeVisible();
  await shot(page, 'journey-09-profile');

  await page.getByRole('link', { name: 'Add credit card' }).click();
  const add = page.getByRole('dialog', { name: 'Add card' });
  await add.getByRole('textbox', { name: 'Name' }).fill('Test User'); // no digits in a card holder's name
  await add.getByRole('textbox', { name: 'Card number' }).fill('5555 5555 5555 4444'); // test number, Mastercard
  await add.getByRole('textbox', { name: 'MM/YY' }).fill('12/30');
  await add.getByRole('textbox', { name: 'CVV' }).fill('123');
  await expect(page.getByText(user.email)).toBeVisible(); // the profile under the sheet has loaded
  await shot(page, 'journey-10-add-card');
  await add.getByRole('button', { name: 'Add card' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'mastercard card ending 4444' })).toBeVisible();
  await shot(page, 'journey-11-card-added');

  const html = page.locator('html');
  const before = await html.getAttribute('data-theme');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('switch', { name: 'Dark theme' }).click();
  await expect(html).not.toHaveAttribute('data-theme', before!);
  await shot(page, 'journey-12-theme');

  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  expect(await page.context().cookies()).toEqual([]);
  await shot(page, 'journey-13-logged-out');
  expect(errors).toEqual([]);
});
