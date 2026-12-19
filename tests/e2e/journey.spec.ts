import { expect, test } from '@playwright/test';

import { DELIVERY_TIMEOUT, shot, tshirtToCart } from '../helpers';

// The whole M2 path in one session, by clicks only, for a user who has just registered through the form (Julia is not changed):
// register → profile → add a card → Order delivery → pay with a promo → track to Delivered → history → notification → log out.
// Real clock: the server decides when the flight (FLIGHT_SCALE: seconds) ends.
test('journey: register → card → order delivery → pay with promo → track to Delivered → history → notification → log out', { tag: '@screens' }, async ({ page }) => {
  test.slow(); // the whole path against the real API: Argon2 on sign-up, payment, a flight
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const email = `e2e-${crypto.randomUUID()}@example.com`;

  await page.goto('/');
  await shot(page, 'journey-01-onboarding');
  await page.getByRole('link', { name: 'Sign up' }).click();
  await expect(page).toHaveURL('/register');
  await page.getByPlaceholder('Name').fill('Journey User');
  await page.getByPlaceholder('E-mail').fill(email);
  await page.getByPlaceholder('Password').fill('e2e-password');
  await shot(page, 'journey-02-register');
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page).toHaveURL('/home');
  await expect(page.getByText('All paid')).toBeVisible(); // a new user: nothing yet

  // profile and a card
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Profile' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText(email)).toBeVisible();
  await shot(page, 'journey-03-profile');
  await page.getByRole('link', { name: 'Add credit card' }).click();
  const add = page.getByRole('dialog', { name: 'Add card' });
  await add.getByRole('textbox', { name: 'Name' }).fill('Journey User');
  await add.getByRole('textbox', { name: 'Card number' }).fill('5555 5555 5555 4444'); // test number, Mastercard
  await add.getByRole('textbox', { name: 'MM/YY' }).fill('12/30');
  await add.getByRole('textbox', { name: 'CVV' }).fill('123');
  await add.getByRole('button', { name: 'Add card' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'mastercard card ending 4444' })).toBeVisible();
  await shot(page, 'journey-04-card-added');

  // Order delivery
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Home' }).click();
  await page.getByRole('link', { name: 'Order delivery' }).click();
  await tshirtToCart(page);
  await page.getByRole('button', { name: 'Checkout' }).click();
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  await expect(page.getByText(/^Step 3 of 3/)).toBeVisible();
  await shot(page, 'journey-05-order-summary');
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  const pay = page.getByRole('button', { name: /^Pay [A-Z0-9]+$/ });
  await expect(pay).toBeVisible();
  const trackingNumber = (await pay.getAttribute('aria-label'))!.replace('Pay ', '').trim();
  await shot(page, 'journey-06-awaiting-payment');

  // payment with a promo
  await pay.click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL(/\/promo\?order=/);
  await page.getByRole('button', { name: /American Eagle/ }).click(); // the order's shop: a promo is for its own shop's orders
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText('**** 4444')).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeVisible();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await shot(page, 'journey-07-payment-promo');
  await sheet.locator('button[type=submit]').click();
  await expect(sheet).toBeHidden(); // the promo screen pays on its own
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Home' }).click();

  // tracking to Delivered
  await page.getByRole('button', { name: new RegExp(`(Track|Details) ${trackingNumber}`) }).click(); // a flight takes seconds: still in flight or already delivered
  await expect(page).toHaveURL(/\/track\/.+/);
  await expect(page.locator('[aria-current="step"]')).toBeVisible();
  await shot(page, 'journey-08-tracking');
  await expect(page.locator('[aria-current="step"]')).toContainText('Delivered', { timeout: DELIVERY_TIMEOUT });
  await page.getByRole('button', { name: 'Delivery steps' }).click();
  await shot(page, 'journey-09-delivered');

  // history, found by the tracking number
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home');
  await page.getByRole('link', { name: 'Show all' }).click();
  await expect(page).toHaveURL('/history');
  await page.getByPlaceholder('Search by number or store').fill(trackingNumber);
  await expect(page.getByRole('article')).toHaveCount(1);
  await expect(page.getByRole('article')).toContainText(trackingNumber);
  await shot(page, 'journey-10-history');

  // the notification about the delivery
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home'); // the header (and its menu) belongs to each page: act only on the new one
  await page.getByRole('link', { name: /Notifications/ }).click();
  await expect(page).toHaveURL('/notifications');
  await expect(page.getByRole('listitem').first()).toContainText(trackingNumber);
  await shot(page, 'journey-11-notification');

  // log out
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/home'); // the header (and its menu) belongs to each page: act only on the new one
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/sign');
  expect(await page.context().cookies()).toEqual([]);
  await shot(page, 'journey-12-logged-out');
  expect(errors).toEqual([]);
});
