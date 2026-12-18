import { expect, test } from '@playwright/test';

import { newCard, newOrder, shot, signUp } from '../helpers';

// Payment screens on the real API; plata by mono is the stand-in (tests/e2e/mono_stub.py).

async function openSheet(page: import('@playwright/test').Page, trackingNumber: string) {
  await page.goto('/home');
  await page.getByRole('button', { name: `Pay ${trackingNumber}` }).click();
  return page.getByRole('dialog', { name: 'Payment' });
}

test('mono: sheet → mono page → "Confirming payment…" → tracking with takeoff countdown', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);

  await expect(sheet.getByRole('radio', { name: /plata by mono/ })).toBeChecked();
  await expect(sheet.getByText('Test mode')).toBeVisible();
  await expect(sheet.getByText('4242 4242 4242 4242')).toBeVisible();
  await expect(sheet.getByPlaceholder('Enter CVV')).toBeHidden();
  const shown = (await sheet.getByText(/Pay in UAH: ₴/).textContent())!.replace(/[^\d.]/g, ''); // what the sheet says mono will charge
  expect(shown).toMatch(/^\d+\.\d{2}$/);
  await shot(page, 'payment-mono');

  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText('Simulation: no real charge')).toBeVisible();
  await expect(sheet.getByText('Add a credit card')).toBeVisible(); // a fresh user has no card
  await shot(page, 'payment-card');
  await sheet.getByRole('radio', { name: /plata by mono/ }).check();

  const bodies: unknown[] = [];
  page.on('request', (r) => /\/pay$/.test(r.url()) && bodies.push(r.postDataJSON()));
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(page).toHaveURL(/\/pay\//); // the stand-in's page
  await expect(page.getByRole('heading', { name: `Pay ${shown} UAH` })).toBeVisible(); // the invoice is for exactly that
  expect(bodies).toEqual([{ method: 'mono', version: 1 }]);

  // The invoice is open: coming back shows the wait screen
  const paid = `/order/${order.id}/paid`;
  const mono = page.url();
  await page.goto(paid);
  await expect(page.getByRole('heading', { name: 'Confirming payment…' })).toBeVisible();
  await shot(page, 'payment-confirming');

  await page.goto(mono);
  await page.getByRole('button', { name: 'Pay', exact: true }).click();
  await expect(page).toHaveURL(`/track/${order.id}`);
  await expect(page.getByText('Accepted')).toBeVisible();
  await expect(page.getByRole('timer')).toContainText('Takeoff in');
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeVisible();
  await shot(page, 'tracking-takeoff');
});

test('mono with a promo: the ₴ in the sheet is the invoice amount', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page, undefined, 'DXL');
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await page.getByRole('button', { name: /DXL/ }).click(); // -5 %: discounts that land on half a cent are rounded up, as the server does
  const withPromo = page.getByRole('dialog', { name: 'Payment' });
  await expect(withPromo.getByText('DXL -5% on delivery')).toBeVisible();
  const shown = (await withPromo.getByText(/Pay in UAH: ₴/).textContent())!.replace(/[^\d.]/g, '');
  await withPromo.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(page.getByRole('heading', { name: `Pay ${shown} UAH` })).toBeVisible();
});

test('mono declined: "Payment didn\'t go through" and Pay again', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await page.getByRole('button', { name: 'Decline' }).click();
  await expect(page).toHaveURL(`/order/${order.id}/paid`);
  await expect(page.getByRole('heading', { name: "Payment didn't go through" })).toBeVisible();
  await shot(page, 'payment-failed');
  await page.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(page.getByRole('dialog', { name: 'Payment' })).toBeVisible();
});

test('demo card: paid at once, cancel before takeoff → Cancelled, both transactions in the history', async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText(`Visa **** ${card.last4}`)).toBeVisible();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet).toBeHidden();

  await page.goto(`/track/${order.id}`);
  await page.getByRole('button', { name: 'Cancel order' }).click();
  const dialog = page.getByRole('dialog', { name: 'Cancel this order?' });
  await expect(dialog.getByRole('button', { name: 'Keep order' })).toBeFocused();
  await shot(page, 'cancel-confirm');
  await dialog.getByRole('button', { name: 'Keep order' }).click();
  await expect(dialog).toBeHidden();
  await page.getByRole('button', { name: 'Cancel order' }).click();
  await dialog.getByRole('button', { name: 'Cancel order' }).click();
  await expect(page.getByText('Order cancelled', { exact: true })).toBeVisible();
  await shot(page, 'tracking-cancelled');

  await page.getByRole('link', { name: 'View transactions' }).click();
  await expect(page).toHaveURL('/transactions');
  const rows = page.getByRole('listitem');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText('Refund');
  await expect(rows.nth(0)).toContainText(order.trackingNumber);
  await expect(rows.nth(0)).toContainText('Refunded');
  await expect(rows.nth(1)).toContainText('Payment');
  await expect(rows.nth(1)).toContainText('Refunded'); // the refunded demo payment, like mono's (#152)
  await expect(rows.nth(1)).toContainText('$');
  await shot(page, 'transactions');
});

test('demo card over the limit (429): the sheet shows the message and stays open', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  const order = await newOrder(page);
  // The API's own answer over the limit (backend limits.hit); paying 11 orders for real is the backend's test.
  await page.route('**/api/orders/*/pay', (route) => route.fulfill({
    status: 429,
    headers: { 'Retry-After': '3600' },
    json: { message: 'Too many attempts. Try again in 60 minutes.', field: null, code: 'demo_card' },
  }));
  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet.getByRole('alert')).toHaveText('Too many attempts. Try again in 60 minutes.');
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toBeEnabled();
});

test('mono payment shows $ and ₴; no cancel button after takeoff', async ({ page }) => {
  test.slow(); // 30 s before departure
  await signUp(page);
  const order = await newOrder(page);
  const r = await page.request.post(`/api/orders/${order.id}/pay`, { data: { method: 'mono' } });
  await page.goto((await r.json()).pageUrl);
  await page.getByRole('button', { name: 'Pay', exact: true }).click();
  await expect(page).toHaveURL(`/track/${order.id}`);
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Cancel order' })).toBeHidden({ timeout: 40_000 });
  await expect(page.getByRole('timer')).toBeHidden();

  await page.goto('/transactions');
  const row = page.getByRole('listitem').first();
  await expect(row).toContainText('plata by mono');
  await expect(row).toContainText('₴');
  await expect(row).toContainText('Paid');
});

test('transactions: empty, error with Try again, menu entry', async ({ page }) => {
  await signUp(page);
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route('**/api/payments', async (r) => (await held, r.continue()));
  await page.goto('/transactions');
  await expect(page.getByRole('status', { name: 'Loading' })).toBeVisible(); // skeleton rows
  await shot(page, 'transactions-loading');
  release();
  await expect(page.getByText('No transactions yet')).toBeVisible();
  await shot(page, 'transactions-empty');

  let fail = true;
  await page.route('**/api/payments', (r) => (fail ? r.fulfill({ status: 500, json: { message: 'Down' } }) : r.continue()));
  await page.goto('/transactions');
  await expect(page.getByText('Couldn’t load transactions.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  await shot(page, 'transactions-error');
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('No transactions yet')).toBeVisible();

  await page.goto('/home');
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('link', { name: 'Transactions' }).click();
  await expect(page).toHaveURL('/transactions');
});

test('cancel refused (409): the order was cancelled elsewhere, the screen shows its real state', async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page, { cardId: card.id });
  // An open but silent socket: the server would announce the other tab's cancel (on the first tick too, #236) and the
  // screen would change before the click below; this test is about the 409 answer.
  await page.routeWebSocket(/\/ws\?ticket=/, () => {});
  await page.goto(`/track/${order.id}`);
  await page.getByRole('button', { name: 'Cancel order' }).click();
  expect((await page.request.post(`/api/orders/${order.id}/cancel`)).status()).toBe(200); // "another tab"
  await page.getByRole('dialog', { name: 'Cancel this order?' }).getByRole('button', { name: 'Cancel order' }).click();
  await expect(page.getByText('Order cancelled', { exact: true })).toBeVisible();
});
