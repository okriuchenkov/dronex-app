import { execFileSync } from 'node:child_process';

import { expect, test, type APIResponse, type Page } from '@playwright/test';

// Screenshot of a test tagged @screens (after icons and images load, animations stopped: spinners in the start frame) to test-results/screens/<name>-<project>.png + no horizontal overflow.
export async function shot(page: Page, name: string): Promise<void> {
  const project = test.info().project.name;
  // Only tests tagged @screens also run in the light theme (playwright.config.ts): without the tag there would be no light screenshot.
  if (project === 'dark') expect(test.info().tags, "a test that calls shot() needs { tag: '@screens' }").toContain('@screens');
  // Icons are CSS mask-image SVGs and <img>s load lazily: wait until every one is decoded, or the shot races them.
  // No rAF/timers here: some tests run with page.clock paused.
  await page.evaluate(async () => {
    const urls = new Set<string>();
    for (const el of document.querySelectorAll('*')) {
      const url = /url\("?(.+?)"?\)/.exec(getComputedStyle(el).maskImage)?.[1];
      if (url) urls.add(url);
    }
    for (const img of document.images) urls.add(img.currentSrc || img.src);
    // Fresh Image objects share the browser cache; the page DOM stays untouched (no hydration mismatch).
    await Promise.all([...urls].map((src) => Object.assign(new Image(), { src }).decode().catch(() => {})));
  });
  // caret: 'initial' - the default 'hide' writes style="caret-color: transparent" into inputs; a shot taken before hydration then causes a
  // hydration mismatch, and the dev-tools issue badge (aria-label "Open Next.js Dev Tools") appears and collides with getByRole('button', { name: 'Next' }).
  await page.screenshot({ path: `test-results/screens/${name}-${project}.png`, fullPage: true, animations: 'disabled', caret: 'initial' });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

// Test-only demo password: the e2e API seeds the demo with it (playwright.config.ts). Not a secret.
export const DEMO_PASSWORD = 'demo-pass-e2e';
export const DEMO_EMAIL = 'julia_mayer@gmail.com';

// Real sign-in through the API in the page's context: the HttpOnly session cookie lands in the browser.
export async function loginAs(page: Page): Promise<void> {
  const r = await page.request.post('/api/auth/login', { data: { email: DEMO_EMAIL, password: DEMO_PASSWORD } });
  expect(r.status()).toBe(200);
}

// A fresh user with a random e-mail (signed in): its home has no orders.
export async function signUp(page: Page): Promise<{ email: string; password: string }> {
  const user = { email: `e2e-${crypto.randomUUID()}@example.com`, password: 'e2e-password' };
  const r = await page.request.post('/api/auth/register', { data: { name: 'E2E User', ...user } });
  expect(r.status()).toBe(201);
  return user;
}

// For the signed-in user, through the API: a test card (brand, last 4 and expiry only) and an order in the delivery zone.
export async function newCard(page: Page): Promise<{ id: string; last4: string }> {
  const r = await page.request.post('/api/cards', { data: { holder: 'Test User', brand: 'visa', last4: '4242', exp: '12/30' } });
  expect(r.status()).toBe(201);
  return r.json();
}

export interface TestOrder { id: string; trackingNumber: string; shop: string; goods: number; amount: number; taxes: number }

// The status a call must answer; if not, the failure message carries the response body (`out_of_stock`, ...), not a bare number.
async function expectStatus(r: APIResponse, status: number, what: string): Promise<void> {
  expect(r.status(), `${what}: ${(await r.text()).slice(0, 300)}`).toBe(status);
}

// An order is made only from the cart. If the cart is empty, one pack of the shop's deepest product (the most shelf rows, then the
// cheapest, then by name: always the same one) goes in, in its cheapest variant (then the variants' order): the same row every run.
// Parallel tests take from the same shared shelves (and repeated runs keep taking), so a test first puts on the row what it is about to
// take (restockCart, e2e_db.py restock): every taker adds its own units and none can starve another. A demo's own row is left alone.
// A cart that already has lines is checked out as it is: `shopName`, when given, must be its shop.
const deepest = new Map<string, string>();

async function stockCart(page: Page, shopName: string): Promise<void> {
  const products: { id: string; name: string; fromPrice: number; shopName: string | null }[] = await (await page.request.get('/api/products')).json();
  const detail = async (id: string): Promise<Offer[]> =>
    ((await (await page.request.get(`/api/products/${id}`)).json()).variants as { offers: Offer[] }[])
      .flatMap((v) => v.offers).filter((o) => o.shop.name === shopName);
  if (!deepest.has(shopName)) {
    const sold = await Promise.all(products.filter((p) => !p.shopName || p.shopName === shopName).map(async (p) => ({ p, rows: (await detail(p.id)).length })));
    const [best] = sold.filter((x) => x.rows).sort((x, y) => y.rows - x.rows || x.p.fromPrice - y.p.fromPrice || x.p.name.localeCompare(y.p.name));
    if (!best) throw new Error(`no product on the shelves of ${shopName}`);
    deepest.set(shopName, best.p.id);
  }
  const offers = await detail(deepest.get(shopName)!);
  if (!offers.length) throw new Error(`no offers of ${shopName}`);
  const best = offers.reduce((a, b) => (b.price < a.price ? b : a)); // the cheapest, then the first in the variants' order
  await expectStatus(await page.request.post('/api/cart/items', { data: { stockId: best.stockId, quantity: 1 } }), 200, `add to cart (${shopName})`);
}

// Puts on the shared shelf rows what the cart holds, just before the cart is checked out (e2e_db.py restock).
// A demo guest's shelves are its own: nothing to restock, and no subprocess in the middle of tests that race a clock (fleet.spec).
const demoPages = new WeakSet<Page>();

export async function restockCart(page: Page): Promise<void> {
  if (demoPages.has(page)) return;
  const cart: { lines: { stockId: string; quantity: number }[] } = await (await page.request.get('/api/cart')).json();
  restockRows(cart.lines.map((l) => [l.stockId, l.quantity]));
}

function restockRows(rows: (string | number)[][]): void {
  if (rows.length) execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'restock', ...rows.flat().map(String)]);
}

// For a test that adds a product by clicks: puts `quantity` more of that shelf row on first (a no-op on a demo's own row).
export async function restock(page: Page, product: string, variant: string, shop: string, quantity: number): Promise<void> {
  restockRows([[await stockIdOf(page, product, variant, shop), quantity]]);
}

export async function newOrder(page: Page, pay?: { cardId: string; promoId?: string }, shopName?: string): Promise<TestOrder> {
  const cart: { shop: { name: string } | null; lines: unknown[] } = await (await page.request.get('/api/cart')).json();
  if (!cart.lines.length) await stockCart(page, shopName ?? 'American Eagle');
  else if (shopName) expect(cart.shop?.name, 'newOrder checks out the cart as it is: its shop is not the one asked for').toBe(shopName);
  await restockCart(page);
  const [address] = await (await page.request.get('/api/addresses/suggest')).json();
  const r = await page.request.post('/api/orders', { data: { address } });
  await expectStatus(r, 201, 'newOrder: POST /api/orders');
  const order = await r.json();
  if (pay) await expectStatus(await page.request.post(`/api/orders/${order.id}/pay`, { data: pay }), 200, 'newOrder: pay');
  return order;
}

// An unpaid order without lines, as the orders from before M6b still in the database (the API cannot make one any more): see e2e_db.py.
export function bareOrder(email: string): { id: string; trackingNumber: string } {
  return JSON.parse(execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'bare', email]).toString());
}

// A paid order waits 30 s before the drone leaves (backend flight.HOLD_S), then flies seconds (FLIGHT_SCALE).
export const DELIVERY_TIMEOUT = 45_000;

// The id of one of the demo's orders by its tracking number.
export async function demoOrderId(page: Page, trackingNumber: string): Promise<string> {
  const orders: { id: string; trackingNumber: string }[] = await (await page.request.get('/api/orders')).json();
  return orders.find((o) => o.trackingNumber === trackingNumber)!.id;
}

// Payment requests sent by the page: their JSON bodies.
export function payBodies(page: Page): unknown[] {
  const bodies: unknown[] = [];
  page.on('request', (r) => /\/api\/orders\/[^/]+\/pay$/.test(r.url()) && bodies.push(r.postDataJSON()));
  return bodies;
}

// The newest letter to `to` in Mailpit (e2e SMTP target, :8025). The letter leaves after the API answer, so poll up to 10 s.
export async function readMail(to: string): Promise<{ subject: string; text: string }> {
  const base = 'http://localhost:8025/api/v1';
  let id: string | undefined;
  await expect.poll(async () => {
    const found = await (await fetch(`${base}/search?query=${encodeURIComponent(`to:"${to}"`)}`)).json();
    id = found.messages?.[0]?.ID; // newest first
    return id;
  }, { timeout: 10_000, message: `no mail to ${to}` }).toBeTruthy();
  const m = await (await fetch(`${base}/message/${id}`)).json();
  return { subject: m.Subject, text: m.Text };
}

// Gives an order one flight event in the e2e database (the generator draws none at a tiny FLIGHT_SCALE): see e2e_db.py.
export function setEvent(orderId: string, at: number, kind: 'wind' | 'hold', delayS: number): void {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'event', orderId, String(at), kind, String(delayS)]);
}

// An open but silent WebSocket, for a test about one request of its own: the socket's first tick names every order of the
// user (#236) and the screen refetches about a second after it opens, which would get there before the test's click.
export const silentSocket = (page: Page): Promise<void> => page.routeWebSocket(/\/ws\?ticket=/, () => {});

// A fresh demo account (signed in): its own fleet of three drones, two of them in the air for hours, DX-03 free.
export async function newDemo(page: Page): Promise<{ cardId: string }> {
  const r = await page.request.post('/api/auth/demo');
  expect(r.status()).toBe(201);
  demoPages.add(page);
  const [card] = await (await page.request.get('/api/cards')).json();
  return { cardId: card.id };
}

// Moves a paid order's takeoff (seconds from now) and sets its flight time in the e2e database: a breakdown moves an order only when
// the fleet's busy times are far apart, and a scaled flight lasts under a second (see e2e_db.py).
export function planOrder(orderId: string, departsInS: number, flightS: number): void {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'plan', orderId, String(departsInS), String(flightS)]);
}

interface Offer { stockId: string; shop: { name: string }; price: number }

// The cart of the signed-in user gets a product, through the API: the shelf row of (product, variant, shop) as this user sees it (a demo has its own).
async function stockIdOf(page: Page, product: string, variant: string, shop: string): Promise<string> {
  const [{ id }] = await (await page.request.get(`/api/products?q=${encodeURIComponent(product)}`)).json();
  const detail: { variants: { label: string; offers: Offer[] }[] } = await (await page.request.get(`/api/products/${id}`)).json();
  return detail.variants.find((v) => v.label === variant)!.offers.find((o) => o.shop.name === shop)!.stockId;
}

export async function addToCart(page: Page, product: string, variant: string, shop: string, quantity = 1): Promise<void> {
  const stockId = await stockIdOf(page, product, variant, shop);
  await expectStatus(await page.request.post('/api/cart/items', { data: { stockId, quantity } }), 200, `addToCart ${product}`);
}

// By clicks, from the catalog: a T-shirt (American Eagle, the one shop of it) into the cart, then the cart screen.
export async function tshirtToCart(page: Page): Promise<void> {
  await page.getByRole('searchbox', { name: 'Search products' }).fill('t-shirt');
  await page.getByRole('link', { name: /Classic crew T-shirt/ }).click();
  await page.getByRole('button', { name: 'Add to cart' }).click();
  await page.getByRole('link', { name: 'Open cart' }).click();
  await expect(page.getByRole('heading', { name: 'Cart' })).toBeVisible();
  await restockCart(page); // the checkout that follows takes it from the shared shelf
}

// The cart screen → Checkout → the address "34 Worth St" → step 3.
export async function checkoutTo34Worth(page: Page): Promise<void> {
  await restockCart(page);
  await page.getByRole('button', { name: 'Checkout' }).click();
  await page.getByPlaceholder('Enter delivery address').fill('worth');
  await page.getByRole('button', { name: /34 Worth St/ }).click();
  await expect(page.getByText(/^Step 3 of 3/)).toBeVisible();
}

// Sets an unpaid order's hold to end `secondsLeft` from now (negative: it has ended) in the e2e database: the real one lasts 15 minutes.
export function setHold(orderId: string, secondsLeft: number): void {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'hold', orderId, String(secondsLeft)]);
}
