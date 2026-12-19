import { expect, test, type Page } from '@playwright/test';

import { newOrder, shot, signUp } from '../helpers';

interface Offer { stockId: string; shop: { name: string }; flightMinutes: number | null }
interface Detail { variants: { label: string; offers: Offer[] }[] }

// The shelf row of a showcase product (seed: backend/app/seed_data.py), through the API.
async function stockOf(page: Page, product: string, variant: string, shop: string): Promise<string> {
  const [{ id }] = await (await page.request.get(`/api/products?q=${encodeURIComponent(product)}`)).json();
  const detail: Detail = await (await page.request.get(`/api/products/${id}`)).json();
  return detail.variants.find((v) => v.label === variant)!.offers.find((o) => o.shop.name === shop)!.stockId;
}

async function addToCart(page: Page, product: string, variant: string, shop: string, quantity = 1): Promise<void> {
  const stockId = await stockOf(page, product, variant, shop);
  expect((await page.request.post('/api/cart/items', { data: { stockId, quantity } })).status()).toBe(200);
}

// A shop row of the product screen: the radio and its label text
const row = (page: Page, shop: string) => page.locator('label').filter({ hasText: shop });
// The product screen's add bar is sticky: a full-page shot shows it where the viewport ended, so shoot with a viewport as tall as the page.
const productShot = async (page: Page, name: string) => {
  await page.setViewportSize({ width: 375, height: 1500 });
  await expect.poll(() => page.locator('main img').evaluateAll((l) => l.every((i) => (i as HTMLImageElement).complete && (i as HTMLImageElement).naturalWidth > 0))).toBe(true);
  await shot(page, name);
  await page.setViewportSize({ width: 375, height: 812 });
};
const entry = (page: Page, count: number) => page.getByRole('link', { name: `Cart, ${count} item${count === 1 ? '' : 's'}` });

test('search, product with three pharmacies, add to cart, the count on the entry', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await page.goto('/catalog');
  await expect(page.getByRole('heading', { name: 'Catalog' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Paracetamol/ })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Cart' })).toBeVisible(); // empty cart: no count
  await expect(page.getByRole('link', { name: /Paracetamol/ })).toContainText('from $2.98'); // several prices
  await expect(page.getByRole('link', { name: /Slim fit jeans/ })).toContainText('$49'); // one price: no "from"
  await expect(page.getByRole('link', { name: /Slim fit jeans/ })).not.toContainText('from');
  await shot(page, 'catalog');

  await page.getByRole('button', { name: 'Pharmacy' }).click();
  await expect(page.getByRole('button', { name: 'Pharmacy' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('link', { name: /Paracetamol/ })).toBeVisible();
  await expect(page.getByRole('link', { name: /T-shirt/ })).toBeHidden();
  await page.getByRole('button', { name: 'Pharmacy' }).click();

  await page.getByRole('searchbox', { name: 'Search products' }).fill('unicorn');
  await expect(page.getByText('Nothing found')).toBeVisible();
  await expect(page.getByText('No product matches “unicorn”. Check the spelling or pick a category.')).toBeVisible();
  await shot(page, 'catalog-empty');
  await page.getByRole('button', { name: 'Clear' }).click();
  await expect(page.getByRole('searchbox', { name: 'Search products' })).toHaveValue('');
  await expect(page.getByRole('link', { name: /Paracetamol/ })).toBeVisible();

  await page.getByRole('searchbox', { name: 'Search products' }).fill('paracetamol');
  await page.getByRole('link', { name: /Paracetamol 500 mg/ }).click();
  await expect(page.getByRole('heading', { name: 'Product' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Paracetamol 500 mg' })).toBeVisible();

  // pack "10 tablets": three pharmacies with prices; Tribeca Care has 4 left
  await expect(page.getByRole('radio', { name: '10 tablets' })).toBeChecked();
  const rows = page.getByRole('radio', { name: /Pharmacy|Drugstore/ });
  await expect(rows).toHaveCount(3);
  for (const name of ['Meds Pharmacy', 'Tribeca Care Pharmacy', 'Seaport Drugstore']) {
    await expect(row(page, name)).toContainText(/\$\d+\.\d{2}/);
  }
  const tribeca = row(page, 'Tribeca Care Pharmacy');
  await expect(tribeca).toContainText('4 left');
  await expect(tribeca).toContainText(/\$3\.4[56]/); // 3.20 × 1.08
  await expect(page.getByText('min flight')).toHaveCount(0); // no earlier order: the address is unknown
  await productShot(page, 'product');

  // 2 left in Seaport's 20-tablet pack: the red style, and the quantity stops at 2
  await page.getByRole('radio', { name: '20 tablets' }).check({ force: true });
  await expect(row(page, 'Seaport Drugstore')).toContainText('2 left');
  await page.getByRole('button', { name: 'More' }).click();
  await expect(page.getByRole('button', { name: 'More' })).toBeDisabled();
  await productShot(page, 'product-low-stock');
  await page.getByRole('radio', { name: '10 tablets' }).check({ force: true });

  // the quantity stops at what is left in the chosen shop
  await page.getByRole('radio', { name: /Tribeca Care Pharmacy/ }).check({ force: true });
  const plus = page.getByRole('button', { name: 'More' });
  for (let i = 0; i < 6; i++) if (await plus.isEnabled()) await plus.click();
  await expect(page.getByLabel('Quantity')).toHaveText('4');
  await expect(plus).toBeDisabled();
  await page.getByRole('button', { name: 'Fewer' }).click();
  await page.getByRole('button', { name: 'Fewer' }).click();

  await page.getByRole('button', { name: 'Add to cart' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Added to cart' })).toBeVisible();
  await expect(entry(page, 2)).toBeVisible();
  await productShot(page, 'product-added');
  await page.getByRole('link', { name: 'Open cart' }).click();

  await expect(page).toHaveURL('/cart');
  await expect(page.getByRole('heading', { name: 'Cart' })).toBeVisible();
  await expect(page.getByText('Tribeca Care Pharmacy', { exact: true })).toBeVisible();
  await expect(page.getByText(/^Pharmacy · .+/)).toBeVisible(); // the shop's category before its address
  const line = page.getByRole('listitem').filter({ hasText: 'Paracetamol 500 mg' });
  await expect(line).toContainText('10 tablets');
  await expect(line).toContainText(/\$3\.4[56] each/);
  await expect(page.getByText('Goods · 2 items')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Checkout' })).toHaveCount(0); // Task 9
  await shot(page, 'cart');

  // stepper and remove work on the line
  await line.getByRole('button', { name: 'More' }).click();
  await expect(page.getByText('Goods · 3 items')).toBeVisible();
  await line.getByRole('button', { name: 'Remove' }).click();
  await expect(page.getByText('Your cart is empty')).toBeVisible();
  await expect(page.getByText('Find a product in the catalog and add it here.')).toBeVisible();
  await shot(page, 'cart-empty');
  await page.getByRole('link', { name: 'Open the catalog' }).click();
  await expect(page).toHaveURL('/catalog');
});

test('a product of another shop asks to replace the cart', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addToCart(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy', 3);
  await page.goto('/catalog');
  await expect(entry(page, 3)).toBeVisible();

  await page.getByRole('searchbox', { name: 'Search products' }).fill('t-shirt');
  await page.getByRole('link', { name: /Classic crew T-shirt/ }).click();
  await expect(page.getByRole('radio', { name: /American Eagle/ })).toBeChecked(); // one shop: its row is chosen
  await productShot(page, 'product-one-shop');
  await page.getByRole('button', { name: 'Add to cart' }).click();
  const dialog = page.getByRole('dialog', { name: 'Replace the cart from Meds Pharmacy?' });
  await expect(dialog).toContainText('A cart holds products of one shop. Adding this product removes the 3 items from Meds Pharmacy.');
  await productShot(page, 'product-replace');

  // Keep my cart: nothing changes
  await dialog.getByRole('button', { name: 'Keep my cart' }).click();
  await expect(dialog).toBeHidden();
  await expect(entry(page, 3)).toBeVisible();

  await page.getByRole('button', { name: 'Add to cart' }).click();
  await dialog.getByRole('button', { name: 'Replace cart' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Added to cart' })).toBeVisible();
  await expect(entry(page, 1)).toBeVisible();

  const cart = await (await page.request.get('/api/cart')).json();
  expect(cart.shop.name).toBe('American Eagle');
  expect(cart.lines).toHaveLength(1);
  expect(cart.lines[0].product).toBe('Classic crew T-shirt');
});

test('a line with fewer left than it asks for shows the warning; an empty shelf too', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  // Seaport has 2 left of the 20-tablet pack; Ibuprofen 20 tablets is out of stock at Meds (the cart never checks stock)
  await addToCart(page, 'Paracetamol 500 mg', '20 tablets', 'Seaport Drugstore', 3);
  await page.goto('/cart');
  const line = page.getByRole('listitem').filter({ hasText: 'Paracetamol 500 mg' });
  await expect(line).toContainText('Only 2 left');
  await shot(page, 'cart-only-2-left');

  await line.getByRole('button', { name: 'Fewer' }).click();
  await expect(line).toContainText('Only 2 left'); // 2 asked, 2 left: fits
  await expect(line).toBeVisible();
  await line.getByRole('button', { name: 'Fewer' }).click();
  await expect(line).not.toContainText('Only 2 left');
  await expect(line.getByRole('button', { name: 'Fewer' })).toBeDisabled();
});

test('out of stock in the cart and on the product', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addToCart(page, 'Ibuprofen 200 mg', '20 tablets', 'Meds Pharmacy', 1);
  await page.goto('/cart');
  await expect(page.getByRole('listitem').filter({ hasText: 'Ibuprofen 200 mg' })).toContainText('Out of stock');
  await shot(page, 'cart-out-of-stock');

  await page.goto('/catalog');
  await page.getByRole('searchbox', { name: 'Search products' }).fill('ibuprofen');
  await page.getByRole('link', { name: /Ibuprofen 200 mg/ }).click();
  await page.getByRole('radio', { name: '20 tablets' }).check({ force: true });
  await expect(row(page, 'Meds Pharmacy')).toContainText('Out of stock');
  await expect(page.getByRole('radio', { name: /Meds Pharmacy/ })).toBeDisabled();

  // out of stock in every shop: no seed variant is, so the answer is emptied (the screen's own rule is what is tested)
  await page.route(/\/api\/products\/[^/]+$/, async (route) => {
    const detail: Detail & { variants: { offers: { available: number }[] }[] } = await (await route.fetch()).json();
    for (const v of detail.variants) for (const o of v.offers) o.available = 0;
    await route.fulfill({ json: detail });
  });
  await page.reload();
  await expect(page.getByRole('button', { name: 'Out of stock' })).toBeDisabled();
  await productShot(page, 'product-out-of-stock');
});

test('flight minutes show only for a user who has an order', async ({ page }) => {
  await signUp(page);
  await page.goto('/catalog');
  await page.getByRole('searchbox', { name: 'Search products' }).fill('paracetamol');
  await page.getByRole('link', { name: /Paracetamol 500 mg/ }).click();
  await expect(row(page, 'Meds Pharmacy')).toBeVisible();
  await expect(page.getByText('min flight')).toHaveCount(0);

  await newOrder(page);
  await page.reload();
  await expect(row(page, 'Meds Pharmacy')).toBeVisible();
  const flights = page.getByText(/\d+ min flight/);
  await expect(flights).toHaveCount(3);
  for (const t of await flights.allInnerTexts()) expect(Number(/\d+/.exec(t)![0])).toBeGreaterThan(0);
});
