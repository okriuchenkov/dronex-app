import { expect, test, type Page } from '@playwright/test';

import { addToCart, checkoutTo34Worth, newCard, newDemo, restock, shot, signUp } from '../helpers';

// M6b.9: catalog → cart → checkout → pay, and the refusal at checkout. Fresh users: the demo is shared and counted by other tests.

const row = (page: Page, name: string) => page.locator('dl > div', { hasText: name }).locator('dd');
const money = (text: string) => Number(text.replace('$', ''));

test('search → product → cart → checkout → pay with a card → the live map', { tag: '@screens' }, async ({ page }) => {
  test.slow();
  await signUp(page);
  await newCard(page);
  await restock(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy', 2); // the two the clicks below take from the shared shelf
  await page.goto('/home');
  await page.getByRole('link', { name: 'Order delivery' }).click();
  await expect(page).toHaveURL('/catalog');
  await page.getByRole('searchbox', { name: 'Search products' }).fill('paracetamol');
  await page.getByRole('link', { name: /Paracetamol 500 mg/ }).click();
  await page.locator('label').filter({ hasText: 'Meds Pharmacy' }).click();
  await page.getByRole('button', { name: 'More' }).click();
  await page.getByRole('button', { name: 'Add to cart' }).click();
  await page.getByRole('link', { name: 'Open cart' }).click();

  await expect(page.getByText('Goods · 2 items')).toBeVisible();
  await expect(page.getByText('Simulate: another buyer takes the last ones')).toHaveCount(0); // not a demo account
  await shot(page, 'cart-checkout');
  await page.getByRole('button', { name: 'Checkout' }).click();

  await expect(page.getByRole('heading', { name: 'Delivery' })).toBeVisible();
  await expect(page.getByText('Step 2 of 3 · Delivery address')).toBeVisible();
  await expect(page.getByText('Meds Pharmacy')).toBeVisible();
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await expect(page.getByRole('button', { name: /34 Worth St/ })).toBeVisible();
  await shot(page, 'checkout-address');
  await page.getByRole('button', { name: /34 Worth St/ }).click();

  await expect(page.getByText('Step 3 of 3 · Check the price and flight time')).toBeVisible();
  await expect(row(page, 'Goods · 2 items')).toHaveText(/^\$\d+\.\d\d$/);
  await expect(row(page, 'Total')).toHaveText(/^\$\d+\.\d\d$/);
  await expect(page.getByText(/^About \d+ min$/)).toBeVisible();
  await expect(page.getByText('34 Worth St, New York')).toBeVisible();
  await expect(page.getByText('Simulate: another buyer takes the last ones')).toHaveCount(0);
  const total = money(await row(page, 'Total').innerText());
  expect(money(await row(page, 'Goods').innerText()) + money(await row(page, 'Delivery').innerText()) + money(await row(page, 'Taxes').innerText())).toBeCloseTo(total, 2);
  await shot(page, 'checkout-summary');

  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  expect((await (await page.request.get('/api/cart')).json()).lines).toHaveLength(0); // the cart went into the order
  const [order] = await (await page.request.get('/api/orders')).json();
  expect(order).toMatchObject({ shop: 'Meds Pharmacy', status: 'awaiting_payment' });

  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet.getByText('Goods:')).toBeVisible();
  await expect(sheet.getByRole('button', { name: `Pay $${total.toFixed(2)}` })).toBeVisible(); // the total the user saw
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet).toBeHidden();
  await page.getByRole('button', { name: new RegExp(`(Track|Details) ${order.trackingNumber}`) }).click();
  await expect(page).toHaveURL(/\/track\/.+/);
  await expect(page.locator('[aria-current="step"]')).toBeVisible();
  const [payment] = await (await page.request.get('/api/payments')).json();
  expect(payment.amountUsd).toBeCloseTo(total, 2);
});

test('demo: another buyer takes the last ones → Confirm is refused naming the line → Set to the available number → Confirm → pay', { tag: '@screens' }, async ({ page }) => {
  test.slow();
  await newDemo(page);
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', 'Meds Pharmacy', 3);
  await addToCart(page, 'Vitamin D3 1000 IU', '60 softgels', 'Meds Pharmacy', 1);
  await page.goto('/cart');
  await expect(page.getByText('Demo accounts only. Takes the last packs of the first line (“Paracetamol 500 mg · 20 tablets”), so checkout is refused.')).toBeVisible();
  await checkoutTo34Worth(page);
  const ordersBefore = (await (await page.request.get('/api/orders')).json()).length;

  await expect(page.getByText('Demo accounts only. Takes the last packs of the first line, so Confirm is refused.')).toBeVisible();
  await shot(page, 'checkout-demo');
  await page.getByRole('button', { name: 'Simulate: another buyer takes the last ones' }).click();
  await expect(page.getByText('Done. Another buyer took the last packs of the first line.')).toBeVisible();
  await expect(row(page, 'Goods · 4 items')).toBeVisible(); // nothing refused yet: the page still shows what was asked for
  await page.getByRole('button', { name: 'Confirm' }).click();

  const refusal = page.getByRole('region', { name: 'Some products are not available' });
  await expect(refusal).toContainText('Nothing was reserved and you were not charged. The rest of your cart is unchanged.');
  await expect(refusal).toContainText('Paracetamol 500 mg');
  await expect(refusal).toContainText('You asked for 3. Only 2 left.');
  await expect(refusal).toContainText('1 other line is fine: Vitamin D3 1000 IU · 60 softgels.');
  await expect(page.getByRole('button', { name: 'Confirm' })).toBeDisabled();
  await expect(page.getByText('Fix the lines above to continue.')).toBeVisible();
  await expect(page).toHaveURL('/checkout'); // no navigation: the address stays
  await expect(page.getByText('34 Worth St, New York')).toBeVisible();
  await shot(page, 'checkout-refusal');
  expect(await (await page.request.get('/api/orders')).json()).toHaveLength(ordersBefore); // nothing was taken

  await refusal.getByRole('button', { name: 'Set to 2' }).click();
  await expect(refusal).toBeHidden();
  await expect(row(page, 'Goods · 3 items')).toBeVisible(); // the totals follow the new quantities
  await expect(page.getByRole('button', { name: 'Confirm' })).toBeEnabled();
  await shot(page, 'checkout-refusal-fixed');
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');

  const [order] = await (await page.request.get('/api/orders')).json();
  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet).toBeHidden();
});

test('demo: the cart shows the line that came up short and Checkout waits; Remove in the refusal drops a line', { tag: '@screens' }, async ({ page }) => {
  await newDemo(page);
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', 'Meds Pharmacy', 1); // asks for 1: the demo leaves 0
  await addToCart(page, 'Vitamin D3 1000 IU', '60 softgels', 'Meds Pharmacy', 2);
  await page.goto('/cart');
  await expect(page.getByRole('button', { name: 'Checkout' })).toBeEnabled();
  await page.getByRole('button', { name: 'Simulate: another buyer takes the last ones' }).click();
  await expect(page.getByText('Done. Another buyer took the last packs of “Paracetamol 500 mg · 20 tablets”.')).toBeVisible();
  const line = page.getByRole('listitem').filter({ hasText: 'Paracetamol 500 mg' });
  await expect(line).toContainText('Out of stock');
  await expect(page.getByRole('button', { name: 'Checkout' })).toBeDisabled();
  await expect(page.getByText('Checkout is available when every line is in stock. Change the quantity or remove the line.')).toBeVisible();
  await shot(page, 'cart-demo-short');
  await line.getByRole('button', { name: 'Remove' }).click();
  await expect(page.getByRole('button', { name: 'Checkout' })).toBeEnabled();

  // refused at checkout although the cart screen was fine: a line taken in between. A line that has stock (10 tablets: 12 on the shelf),
  // and the cart screen reloaded, so Checkout is enabled because the server says so, not because the screen is stale.
  await addToCart(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy', 1);
  await page.goto('/cart');
  await expect(page.getByRole('button', { name: 'Checkout' })).toBeEnabled();
  await checkoutTo34Worth(page);
  await page.getByRole('button', { name: 'Simulate: another buyer takes the last ones' }).click();
  await page.getByRole('button', { name: 'Confirm' }).click();
  const refusal = page.getByRole('region', { name: 'Some products are not available' });
  await expect(refusal).toContainText('You asked for 1. Out of stock.');
  await expect(refusal.getByRole('button', { name: /^Set to/ })).toHaveCount(0); // nothing left: only Remove
  await refusal.getByRole('button', { name: 'Remove' }).click();
  await expect(refusal).toBeHidden();
  await expect(page.getByRole('button', { name: 'Confirm' })).toBeEnabled();
  expect((await (await page.request.get('/api/cart')).json()).lines).toHaveLength(1);
});

test('the payment sheet total equals the order total with a promo applied', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  await addToCart(page, 'Oxford shirt', 'XL · White', 'DXL', 2); // DXL: a -5 % promo on delivery
  await page.goto('/cart');
  await checkoutTo34Worth(page);
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  const [order] = await (await page.request.get('/api/orders')).json();
  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await page.getByRole('button', { name: /DXL/ }).click();
  const withPromo = page.getByRole('dialog', { name: 'Payment' });
  await expect(withPromo.getByText('DXL -5% on delivery')).toBeVisible();
  const shown = Number((await withPromo.getByRole('button', { name: /^Pay \$/ }).innerText()).replace(/[^\d.]/g, ''));
  expect(shown).toBeGreaterThan(110); // the goods are in it: 2 × $55
  await withPromo.getByRole('radio', { name: /Saved card/ }).check();
  await withPromo.getByPlaceholder('Enter CVV').fill('123');
  await withPromo.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(withPromo).toBeHidden();
  const [payment] = await (await page.request.get('/api/payments')).json();
  expect(payment.amountUsd).toBeCloseTo(shown, 2); // payments.total_usd
});

test('an empty cart has no checkout: the page leads back to the cart', async ({ page }) => {
  await signUp(page);
  await page.goto('/checkout');
  await expect(page).toHaveURL('/cart');
  await expect(page.getByText('Your cart is empty')).toBeVisible();
});

test('/order leads to the catalog', async ({ page }) => {
  await signUp(page);
  await page.goto('/order');
  await expect(page).toHaveURL('/catalog');
});

test('a 409 at payment shows its message in the sheet', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  await addToCart(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy', 1);
  await page.goto('/cart');
  await checkoutTo34Worth(page);
  await page.getByRole('button', { name: 'Confirm' }).click();
  await expect(page).toHaveURL('/home');
  const [order] = await (await page.request.get('/api/orders')).json();
  await page.route('**/api/orders/*/pay', (r) => r.fulfill({ status: 409, json: { message: 'Some items are no longer available', code: 'out_of_stock', lines: [] } }));
  await page.getByRole('button', { name: `Pay ${order.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet.getByRole('alert')).toHaveText('Some items are no longer available');
});
