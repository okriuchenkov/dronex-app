import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';

import { expect, test, type Page } from '@playwright/test';

// Records the demo video's screen as a visitor would use the app (scenes: docs/demo/script.md). Run: `npm run demo:record`.
// Writes test-results/demo/demo.webm and captions.json (each scene's caption and its start/end second in the video).
// Waits are on visible results, `hold` is only a pause so a viewer can read.
const OUT = 'test-results/demo';
const wait = { timeout: 90_000 }; // the real model can take a while

const scenes: { scene: number; caption: string; start: number; end: number }[] = [];
let t0 = 0;
const at = () => Math.round(((Date.now() - t0) / 1000) * 10) / 10;
const hold = (page: Page, s: number) => page.waitForTimeout(s * 1000);

async function scene(page: Page, caption: string, run: () => Promise<void>) {
  const start = at();
  await run();
  scenes.push({ scene: scenes.length + 1, caption, start, end: at() });
}

const type = (page: Page, label: string, text: string) => page.getByLabel(label).pressSequentially(text, { delay: 35 });

async function ask(page: Page, text: string) {
  await type(page, 'Message', text);
  await page.getByRole('button', { name: 'Send' }).click();
}

async function openAssistant(page: Page) {
  await page.goto('/home');
  await page.getByRole('link', { name: /Ask the assistant/ }).click();
  await expect(page.getByLabel('Message')).toBeVisible();
}

async function pay(page: Page, trackingNumber: string) {
  await page.getByRole('button', { name: `Pay ${trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').pressSequentially('123', { delay: 120 });
  await hold(page, 1);
  await sheet.getByRole('button', { name: /^Pay \$/ }).click();
  await expect(sheet).toBeHidden();
}

interface Order { id: string; trackingNumber: string; status: string }
const orders = async (page: Page): Promise<Order[]> => (await page.request.get('/api/orders')).json();

// Moves a paid order's takeoff (seconds from now): the 30 s hold of the first payment would be over before the cancel scene.
function plan(id: string, departsInS: number) {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'plan', id, String(departsInS), '600'],
    { env: { ...process.env, E2E_DB_PREFIX: 'dronex_demo' } });
}

test('demo video', async ({ page }) => {
  mkdirSync(OUT, { recursive: true });
  // Page errors in the run log: a take that looks wrong (e.g. no map) says why.
  page.on('console', (m) => { if (m.type() === 'error') console.log('[page]', m.text()); });
  page.on('response', (r) => { if (r.status() >= 400) console.log('[http]', r.status(), r.url().replace(/access_token=[^&]+/, 'access_token=…')); });
  // The Dynamic Island of the frame covers the top of the screen: an empty inset like a phone's safe area (this recording only, not the app).
  await page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => {
    document.head.append(Object.assign(document.createElement('style'), { textContent: 'body{padding-top:47px;box-sizing:border-box}' }));
  }));
  t0 = Date.now();

  await scene(page, 'One tap: a demo account with its own orders, drones and shop shelves', async () => {
    await page.goto('/sign');
    await hold(page, 1.5);
    await page.getByRole('button', { name: 'Try demo' }).click();
    await expect(page).toHaveURL('/home', { timeout: 30_000 }); // a cold first demo account takes a few seconds
    await expect(page.getByRole('article').first()).toBeVisible();
    await hold(page, 3);
  });

  await scene(page, 'Real stock per shop, computed from orders', async () => {
    await page.getByRole('link', { name: 'Order delivery' }).click();
    await expect(page.getByRole('heading', { name: 'Catalog' })).toBeVisible();
    await type(page, 'Search products', 'paracetamol');
    await page.getByRole('link', { name: /Paracetamol 500 mg/ }).click();
    await expect(page.getByRole('radio', { name: /Pharmacy|Drugstore/ })).toHaveCount(3);
    await hold(page, 3);
    await page.getByRole('radio', { name: /Meds Pharmacy/ }).check({ force: true });
    await page.getByRole('button', { name: 'Add to cart' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Added to cart' })).toBeVisible();
    await hold(page, 1.5);
  });

  // The seeded parcel in the air that already met a headwind (the demo account is made so).
  let delayed: Order | undefined;
  await scene(page, 'The server drives the flight; WebSocket pushes position and ETA', async () => {
    await page.goto('/home');
    const all = await orders(page);
    for (const o of all.filter((x) => x.status === 'in_progress').slice(0, 4)) {
      const t = await (await page.request.get(`/api/orders/${o.id}/tracking`)).json();
      if (t.events?.length) { delayed = o; break; }
    }
    expect(delayed, 'the demo has a parcel with a delay').toBeTruthy();
    await page.getByRole('button', { name: new RegExp(`(Track|Details) ${delayed!.trackingNumber}`) }).click();
    await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
    await expect(page.getByText(/Estimated time moved from/)).toBeVisible({ timeout: 10_000 });
    await hold(page, 6);
  });

  await scene(page, 'Answers come from backend tools; the model never computes an ETA', async () => {
    await openAssistant(page);
    await ask(page, 'Where is my parcel and why is it late?');
    await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible(wait);
    await hold(page, 4);
  });

  await scene(page, 'RAG over the delivery rules (pgvector + full text)', async () => {
    await ask(page, 'What do the rules say about refunds?');
    // The scripted model (DEMO_MODEL=test) has no rules index behind it: it only has to answer.
    if (process.env.DEMO_MODEL === 'test') { await hold(page, 1); await expect(page.getByLabel('Message')).toBeEnabled(wait); }
    else await expect(page.getByText(/^From the rules:/)).toBeVisible(wait);
    await hold(page, 4);
  });

  await scene(page, 'The model only proposes; the server checks, the button acts', async () => {
    await ask(page, 'Change the address of my unpaid order to 26 Wall St');
    const card = page.getByRole('region', { name: /^Address change, order / });
    await expect(card).toBeVisible(wait);
    await hold(page, 3.5);
    await card.getByRole('button', { name: 'Change address' }).click();
    await expect(card.getByRole('status')).toContainText('Address changed');
    await hold(page, 2.5);
  });

  const paid: Order[] = [];
  await scene(page, 'A limited fleet: a drone and a takeoff slot fixed at payment', async () => {
    await page.goto('/home');
    const [unpaid] = (await orders(page)).filter((o) => o.status === 'awaiting_payment');
    await pay(page, unpaid.trackingNumber);
    paid.push(unpaid);
    // The second order: the cart from the catalog scene, checked out through the API (the same call the checkout screen makes).
    const [address] = await (await page.request.get('/api/addresses/suggest')).json();
    const r = await page.request.post('/api/orders', { data: { address } });
    expect(r.status()).toBe(201);
    const second: Order = await r.json();
    await page.reload();
    await pay(page, second.trackingNumber);
    paid.push(second);
    await page.getByRole('button', { name: new RegExp(`(Track|Details) ${second.trackingNumber}`) }).click();
    await expect(page.getByText(/All drones are busy\. Yours leaves at/)).toBeVisible();
    await expect(page.getByText('DX-03')).toBeVisible();
    await hold(page, 5);
    // Before the next caption, so its screen change and caption change come together.
    for (const [i, o] of paid.entries()) plan(o.id, 600 * (i + 1)); // neither has taken off
  });

  await scene(page, 'Several orders, one confirmation, run once', async () => {
    await openAssistant(page);
    // Named orders: "my orders that haven't taken off" makes the model check each one and run out of steps (MAX_REQUESTS).
    await ask(page, `Cancel orders ${paid[0].trackingNumber} and ${paid[1].trackingNumber}`);
    const card = page.getByRole('region', { name: /^Cancel \d+ orders?$/ });
    await expect(card).toBeVisible(wait);
    await hold(page, 3.5);
    await card.getByRole('button', { name: /^Cancel \d+ orders?$/ }).click();
    await expect(card.getByRole('status')).toContainText(/cancelled/, wait);
    await hold(page, 3);
  });

  writeFileSync(`${OUT}/captions.json`, JSON.stringify({ duration: at(), scenes }, null, 2));
  await page.close();
  await page.video()!.saveAs(`${OUT}/demo.webm`);
});
