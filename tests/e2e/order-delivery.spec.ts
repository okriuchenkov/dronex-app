import { expect, test, type Page, type WebSocketRoute } from '@playwright/test';

import { addToCart, loginAs, restockCart, shot, signUp, tshirtToCart } from '../helpers';

test.beforeEach(async ({ page }) => {
  await loginAs(page);
});

// A cart with a pack of paracetamol, then the checkout's address step.
async function toAddress(page: Page) {
  await addToCart(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy');
  await page.goto('/cart');
  await restockCart(page); // the checkout takes it from the shared shelf
  await page.getByRole('button', { name: 'Checkout' }).click();
  await expect(page.getByRole('heading', { name: 'Delivery' })).toBeVisible();
  await expect(page.getByText('Step 2 of 3 · Delivery address')).toBeVisible();
}

// Tests that create orders use a fresh user: the demo is shared by every test, and the home, promo and payment
// tests count and pay its orders.
test('a user orders a delivery: price and ETA from the API, the order awaits payment', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await page.goto('/home');
  await expect(page.getByRole('link', { name: 'Order delivery' })).toBeVisible();
  await expect(page.getByText('All paid')).toBeVisible(); // orders loaded, not a spinner
  await shot(page, 'order-home-button');
  await page.getByRole('link', { name: 'Order delivery' }).click();
  await expect(page).toHaveURL('/catalog');
  await tshirtToCart(page);
  await page.getByRole('button', { name: 'Checkout' }).click();

  await expect(page.getByText('Start typing a street and number')).toBeVisible();
  await shot(page, 'order-address-empty');
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  const suggestion = page.getByRole('button', { name: /34 Worth St/ });
  await expect(suggestion).toBeVisible();
  await shot(page, 'order-address-suggestions');
  await suggestion.click();

  await expect(page.getByText('Step 3 of 3 · Check the price and flight time')).toBeVisible();
  const row = (name: string) => page.locator('dl > div', { hasText: name }).locator('dd');
  await expect(row('Total')).toHaveText(/^\$\d+\.\d\d$/);
  await expect(page.getByText(/^About \d+ min$/)).toBeVisible();
  await expect(page.getByText('34 Worth St, New York')).toBeVisible();
  const shown = { goods: await row('Goods').innerText(), amount: await row('Delivery').innerText(), taxes: await row('Taxes').innerText(), total: await row('Total').innerText() };
  await shot(page, 'order-summary');

  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');

  // The shown price is the price of the created order.
  const orders = await (await page.request.get('/api/orders')).json();
  const created = orders[0];
  expect(created).toMatchObject({ shop: 'American Eagle', address: '34 Worth St, New York', status: 'awaiting_payment' });
  expect(`$${created.goods.toFixed(2)}`).toBe(shown.goods);
  expect(`$${created.amount.toFixed(2)}`).toBe(shown.amount);
  expect(`$${created.taxes.toFixed(2)}`).toBe(shown.taxes);
  expect(`$${(created.goods + created.amount + created.taxes).toFixed(2)}`).toBe(shown.total);
});

test('the new order waits for payment on the home screen', async ({ page }) => {
  await signUp(page);
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  const [created] = await (await page.request.get('/api/orders')).json();
  await expect(page.getByRole('button', { name: `Pay ${created.trackingNumber}` })).toBeVisible();
});

test('a lost answer: Confirm again gives the same order, not a second one', async ({ page }) => {
  await signUp(page);
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  const keys: (string | undefined)[] = [];
  let drop = true;
  await page.route('**/api/orders', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback();
    keys.push(route.request().headers()['idempotency-key']);
    if (!drop) return route.continue();
    drop = false;
    await route.fetch(); // the server creates the order, the browser never gets the answer
    await route.fulfill({ status: 502, json: { message: 'Bad gateway' } });
  });
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page.getByText('Bad gateway')).toBeVisible();
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  expect(keys).toHaveLength(2);
  expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/);
  expect(keys[1]).toBe(keys[0]);
  expect(await (await page.request.get('/api/orders')).json()).toHaveLength(1);
});

// A realtime message refetches every query; the price quote is not one of them, and a tap on Confirm meanwhile must not be lost.
test('a realtime message does not redo the quote or drop a tap on Confirm', async ({ page }) => {
  await signUp(page);
  let socket: WebSocketRoute | undefined;
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => { socket = ws; });
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  await expect(page.getByRole('button', { name: 'Confirm' })).toBeEnabled();
  await expect.poll(() => socket).toBeTruthy();
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  await page.route('**/api/orders/quote', async (r) => { await held; await r.continue(); });
  socket!.send(JSON.stringify({ type: 'delivered', orderId: 'x', trackingNumber: 'x' }));
  await page.waitForTimeout(500); // 50 ms after the message the lists refetch; the quote must not
  await page.getByRole('button', { name: 'Confirm' }).click({ force: true }); // a finger does not wait for the button to be enabled
  release();
  await expect(page).toHaveURL('/home');
});

test('summary: change the address, edit the cart and go back', async ({ page }) => {
  await signUp(page); // the cart is the user's: not Julia's
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('broadway');
  await page.getByRole('button', { name: /100 Broadway/ }).click();
  await expect(page.getByText(/^Step 3 of 3/)).toBeVisible();
  await page.getByRole('button', { name: 'Change address' }).click();
  await expect(page.getByText(/^Step 2 of 3/)).toBeVisible();
  await page.getByRole('link', { name: 'Edit cart' }).click();
  await expect(page).toHaveURL('/cart');
  await page.getByRole('button', { name: 'Checkout' }).click();
  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL('/cart');
});

test('Times Square is out of the zone: the error sits under the field', { tag: '@screens' }, async ({ page }) => {
  await signUp(page); // the cart is the user's: not Julia's
  await page.route('**/api/addresses/suggest*', (r) =>
    r.fulfill({ json: [{ label: '1560 Broadway, Times Square, New York', lng: -73.9855, lat: 40.758 }] }));
  await toAddress(page);
  const field = page.getByPlaceholder('Enter delivery address');
  await field.fill('times square');
  await page.getByRole('button', { name: /1560 Broadway/ }).click();

  await expect(page.getByText("We don't deliver there yet")).toBeVisible();
  await expect(page.getByText('Choose an address south of Houston St')).toBeVisible();
  await expect(field).toHaveAttribute('aria-invalid', 'true');
  await expect(field).toHaveValue('1560 Broadway, Times Square, New York');
  await shot(page, 'order-out-of-zone');

  await field.fill('worth');
  await expect(page.getByText("We don't deliver there yet")).toBeHidden();
});

test('address search error and nothing found', { tag: '@screens' }, async ({ page }) => {
  await signUp(page); // the cart is the user's: not Julia's
  let fail = true;
  await page.route('**/api/addresses/suggest*', (r) => (fail ? r.fulfill({ status: 500, json: { message: 'boom' } }) : r.continue()));
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await expect(page.getByText("Couldn't load suggestions")).toBeVisible();
  await shot(page, 'order-search-error');
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('button', { name: /34 Worth St/ })).toBeVisible();

  await page.getByPlaceholder('Enter delivery address').fill('worthzzz');
  await expect(page.getByText('No addresses found')).toBeVisible();
  await shot(page, 'order-address-empty-result');
});

// A realtime message makes every useApi query refetch (lists change); the address search is not such a query.
test('a realtime message does not redo the address search', async ({ page }) => {
  await signUp(page); // the cart is the user's: not Julia's
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => {
    setTimeout(() => ws.send(JSON.stringify({ type: 'delivered', orderId: 'x', trackingNumber: 'x' })), 1500);
  });
  let suggests = 0;
  await page.route('**/api/addresses/suggest*', (r) => { suggests++; return r.continue(); });
  await toAddress(page);
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await expect(page.getByRole('button', { name: /34 Worth St/ })).toBeVisible();
  await page.waitForTimeout(2500); // the message arrives and the lists refetch (50 ms after it)
  expect(suggests).toBe(1);
});
