import { expect, test, type Page, type WebSocketRoute } from '@playwright/test';

import { addToCart, bareOrder, newCard, newDemo, newOrder, setHold, shot, signUp, silentSocket } from '../helpers';

// Payment screens on the real API; plata by mono is the stand-in (tests/e2e/mono_stub.py).

async function openSheet(page: import('@playwright/test').Page, trackingNumber: string) {
  await page.goto('/home');
  await page.getByRole('button', { name: `Pay ${trackingNumber}` }).click();
  return page.getByRole('dialog', { name: 'Payment' });
}

test('mono: sheet → mono page → "Confirming payment…" → tracking with takeoff countdown', { tag: '@screens' }, async ({ page }) => {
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

test('mono declined: "Payment didn\'t go through" and Pay again', { tag: '@screens' }, async ({ page }) => {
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

test('demo card: paid at once, cancel before takeoff → Cancelled, both transactions in the history', { tag: '@screens' }, async ({ page }) => {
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

test('transactions: empty, error with Try again, menu entry', { tag: '@screens' }, async ({ page }) => {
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
  await silentSocket(page); // else the server announces the other tab's cancel and the screen changes before the click below
  await page.goto(`/track/${order.id}`);
  await page.getByRole('button', { name: 'Cancel order' }).click();
  expect((await page.request.post(`/api/orders/${order.id}/cancel`)).status()).toBe(200); // "another tab"
  await page.getByRole('dialog', { name: 'Cancel this order?' }).getByRole('button', { name: 'Cancel order' }).click();
  await expect(page.getByText('Order cancelled', { exact: true })).toBeVisible();
});

// A realtime message refetches /home's orders; a tap on Pay while that runs must not be lost (Pay used to be disabled meanwhile).
async function tapDuringRefetch(page: Page, trackingNumber: string, beforeRelease?: () => Promise<void>) {
  let socket: WebSocketRoute | undefined;
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => { socket = ws; });
  await page.goto('/home');
  const pay = page.getByRole('button', { name: `Pay ${trackingNumber}` });
  await expect(pay).toBeVisible();
  await expect.poll(() => socket).toBeTruthy();
  await beforeRelease?.();
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  const refetch = page.waitForRequest((r) => r.method() === 'GET' && r.url().endsWith('/api/orders'));
  await page.route('**/api/orders', async (r) => { await held; await r.continue(); });
  socket!.send(JSON.stringify({ type: 'delivered', orderId: 'x', trackingNumber: 'x' }));
  await refetch;
  await pay.click({ force: true }); // a finger does not wait for the button to be enabled
  return release;
}

test('a tap on Pay during a background refetch still opens the payment sheet', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  const order = await newOrder(page);
  const release = await tapDuringRefetch(page, order.trackingNumber);
  release();
  await expect(page.getByRole('dialog', { name: 'Payment' })).toBeVisible();
});

test('a tap on Pay during a refetch opens no sheet when the fresh list shows the order paid', async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page);
  const release = await tapDuringRefetch(page, order.trackingNumber, async () => {
    expect((await page.request.post(`/api/orders/${order.id}/pay`, { data: { cardId: card.id } })).status()).toBe(200); // the page does not know yet
  });
  await page.waitForTimeout(300); // the old list would have opened the sheet by now
  await expect(page.getByRole('dialog')).toHaveCount(0);
  release();
  await expect(page.getByRole('button', { name: `Pay ${order.trackingNumber}` })).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

// M6b.10: the order's goods on the sheet, the hold, cancel, back to the cart. Fresh users: the demo is shared.
const MEDS = 'Meds Pharmacy';
const section = (page: Page, name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

async function goodsOrder(page: Page) {
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', MEDS, 2);
  await addToCart(page, 'Vitamin D3 1000 IU', '60 softgels', MEDS, 1);
  return newOrder(page);
}

test('the sheet shows the order lines and the goods row; Cancel order drops it, nothing is charged', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await goodsOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);

  const lines = sheet.getByRole('list', { name: 'Order lines' }).getByRole('listitem');
  await expect(lines).toHaveCount(2);
  await expect(lines.first()).toContainText('Paracetamol 500 mg');
  await expect(lines.first()).toContainText('20 tablets · 2 ×');
  await expect(lines.nth(1)).toContainText('Vitamin D3 1000 IU');
  await expect(sheet.getByText('Goods:')).toBeVisible();
  await expect(sheet.getByText('Delivery:')).toBeVisible();
  await expect(sheet.getByText('Taxes:')).toBeVisible();
  await expect(sheet.getByText(/Reserved for|Reservation expired/)).toHaveCount(0); // a fresh hold: 15 minutes
  await shot(page, 'payment-lines');

  await sheet.getByRole('button', { name: 'Cancel order' }).click();
  const dialog = page.getByRole('dialog', { name: 'Cancel this order?' });
  await expect(dialog).toContainText('You were not charged. Your goods are released at once and the order disappears from your list.');
  await shot(page, 'cancel-dialog');
  await dialog.getByRole('button', { name: 'Keep the order' }).click();
  await expect(dialog).toBeHidden();
  await expect(sheet).toBeVisible();

  await sheet.getByRole('button', { name: 'Cancel order' }).click();
  await dialog.getByRole('button', { name: 'Cancel order' }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByRole('status').filter({ hasText: 'Order cancelled. You were not charged' })).toBeVisible();
  await shot(page, 'cancelled');
  await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
  expect(await (await page.request.get('/api/payments')).json()).toEqual([]);
  expect((await (await page.request.get(`/api/orders/${order.id}`)).json()).status).toBe('cancelled');
});

test('an order without lines (from before M6b) is cancelled the same way', async ({ page }) => {
  const order = bareOrder((await signUp(page)).email);
  const sheet = await openSheet(page, order.trackingNumber);
  await expect(sheet.getByRole('list', { name: 'Order lines' })).toHaveCount(0);
  await expect(sheet.getByText('Amount:')).toBeVisible(); // the old order's one price line
  await sheet.getByRole('button', { name: 'Cancel order' }).click();
  await page.getByRole('dialog', { name: 'Cancel this order?' }).getByRole('button', { name: 'Cancel order' }).click();
  await expect(sheet).toBeHidden();
  await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
});

test('cancel while the order is being paid: the dialog says so; a failed cancel and a vanished order show their messages', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const order = await goodsOrder(page);
  expect((await page.request.post(`/api/orders/${order.id}/pay`, { data: { method: 'mono' } })).status()).toBe(200); // an open invoice: pending
  const sheet = await openSheet(page, order.trackingNumber);
  const dialog = page.getByRole('dialog', { name: 'Cancel this order?' });
  await sheet.getByRole('button', { name: 'Cancel order' }).click();
  await dialog.getByRole('button', { name: 'Cancel order' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('This order is being paid. Try again in a minute.');
  await shot(page, 'cancel-error');
  await dialog.getByRole('button', { name: 'Keep the order' }).click();

  await page.route(`**/api/orders/${order.id}/cancel`, (r) => r.fulfill({ status: 404, json: { message: 'Order not found', field: null, code: null } }));
  await sheet.getByRole('button', { name: 'Cancel order' }).click();
  await expect(dialog.getByRole('alert')).toBeHidden(); // the old message is gone when it opens again
  await dialog.getByRole('button', { name: 'Cancel order' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('Order not found');
  await page.unroute(`**/api/orders/${order.id}/cancel`);
  await page.route(`**/api/orders/${order.id}/cancel`, (r) => r.abort());
  await dialog.getByRole('button', { name: 'Cancel order' }).click();
  await expect(dialog.getByRole('alert')).toHaveText(/./);
  await expect(dialog.getByRole('button', { name: 'Cancel order' })).toBeEnabled(); // retry is possible
});

test('the hold: nothing at first, the time left in its last 5 minutes, "Reservation expired" after it, and Pay still works', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await goodsOrder(page);

  setHold(order.id, 272);
  const sheet = await openSheet(page, order.trackingNumber);
  await expect(sheet.getByText(/^Reserved for [0-4]:\d\d more$/)).toBeVisible();
  await expect(sheet.getByText('After that your goods may go to another buyer. Paying adds 15 minutes.')).toBeVisible();
  const first = await sheet.getByText(/^Reserved for [0-4]:\d\d more$/).textContent();
  await expect(sheet.getByText(/^Reserved for [0-4]:\d\d more$/)).not.toHaveText(first!, { timeout: 3000 }); // it counts down
  await shot(page, 'payment-hold-soon');
  await sheet.press('Escape');
  await expect(page.getByText(/^Reserved for [0-4]:\d\d more$/)).toBeVisible(); // the card on the home screen
  await shot(page, 'home-hold-soon');

  setHold(order.id, -5);
  await openSheet(page, order.trackingNumber);
  await expect(sheet.getByText('Reservation expired')).toBeVisible();
  await expect(sheet.getByText('Your goods were released. We check them again when you pay.')).toBeVisible();
  await shot(page, 'payment-hold-expired');
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText(`**** ${card.last4}`)).toBeVisible();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click(); // the server counts the goods again and holds them
  await expect(sheet).toBeHidden();
  await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
});

test('goods taken meanwhile: Pay is refused naming the line → Back to the cart → the cart has the lines still available, the order is cancelled', { tag: '@screens' }, async ({ page }) => {
  test.slow();
  await newDemo(page);
  const order = await goodsOrder(page);
  setHold(order.id, -1); // the hold ended: its goods count for others again
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', MEDS, 2);
  expect((await page.request.post('/api/cart/another-buyer')).status()).toBe(200); // another buyer takes the last ones: 2 are left

  const sheet = await openSheet(page, order.trackingNumber);
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText('****')).toBeVisible();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();

  const refusal = sheet.getByRole('region', { name: 'Some products are no longer available' });
  await expect(refusal).toContainText('You were not charged. Back to the cart cancels this order and puts the products that are still in stock back into your cart.');
  await expect(refusal).toContainText('Paracetamol 500 mg');
  await expect(refusal).toContainText('You asked for 2. Only 1 left.');
  await expect(sheet.getByRole('button', { name: /^Pay \$/ })).toHaveCount(0);
  await shot(page, 'payment-refusal');
  expect((await (await page.request.get(`/api/orders/${order.id}`)).json()).status).toBe('awaiting_payment'); // nothing was taken
  expect((await (await page.request.get('/api/payments')).json()).filter((p: { orderId: string }) => p.orderId === order.id)).toEqual([]);

  // a failed Back to the cart shows its error and can be tried again
  await page.route(`**/api/orders/${order.id}/back-to-cart`, (r) => r.fulfill({ status: 500, json: { message: 'Something went wrong' } }));
  await sheet.getByRole('button', { name: 'Back to the cart' }).click();
  await expect(sheet.getByRole('alert')).toHaveText('Something went wrong');
  await page.unroute(`**/api/orders/${order.id}/back-to-cart`);
  await sheet.getByRole('button', { name: 'Back to the cart' }).click();
  await expect(page).toHaveURL('/cart');
  await expect(page.getByText('Paracetamol 500 mg', { exact: true })).toBeVisible();
  await expect(page.getByText('Vitamin D3 1000 IU', { exact: true })).toBeVisible();
  const cart = await (await page.request.get('/api/cart')).json();
  expect(cart.lines.map((l: { product: string; quantity: number }) => l.product)).toEqual(['Paracetamol 500 mg', 'Vitamin D3 1000 IU']);
  expect(cart.lines.map((l: { quantity: number }) => l.quantity)).toEqual([1, 1]); // paracetamol cut down to the one that is left
  expect((await (await page.request.get(`/api/orders/${order.id}`)).json()).status).toBe('cancelled');
});

test('375×812: with many lines the sheet scrolls and Pay and Cancel order stay reachable', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  for (const [product, variant] of [['Paracetamol 500 mg', '20 tablets'], ['Vitamin D3 1000 IU', '60 softgels'], ['Ibuprofen 200 mg', '10 tablets'], ['Oral rehydration salts', ''], ['Antacid chewables', '']]) {
    await addToCart(page, product, variant, MEDS);
  }
  const order = await newOrder(page);
  const sheet = await openSheet(page, order.trackingNumber);
  const pay = sheet.getByRole('button', { name: /^Pay \$/ });
  const cancel = sheet.getByRole('button', { name: 'Cancel order' });
  await cancel.scrollIntoViewIfNeeded();
  const box = (await cancel.boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(812);
  await pay.scrollIntoViewIfNeeded();
  await expect(pay).toBeInViewport();
  await sheet.getByRole('list', { name: 'Order lines' }).scrollIntoViewIfNeeded();
  await expect(sheet.getByRole('listitem').first()).toBeInViewport();
});
