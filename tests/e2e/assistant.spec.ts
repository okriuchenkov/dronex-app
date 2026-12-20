import { expect, test, type Page } from '@playwright/test';

import { addToCart, newDemo, newOrder, planOrder, shot, signUp } from '../helpers';

async function tryDemo(page: Page) {
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).click();
  await expect(page).toHaveURL('/home');
}

const send = (page: Page, text: string) => page.getByLabel('Message').fill(text).then(() => page.getByRole('button', { name: 'Send' }).click());

test('demo user asks the main question', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await shot(page, 'assistant-entry-home');
  await page.getByRole('link', { name: /Ask the assistant/ }).click();
  await expect(page).toHaveURL('/assistant');
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Clear chat' })).toHaveCount(0);
  await shot(page, 'assistant-empty');

  await page.getByRole('button', { name: 'Where is my parcel?' }).click();
  await expect(page.getByRole('status').filter({ hasText: /\w/ })).toBeVisible(); // the tool's status line
  await expect(page.getByLabel('Message')).toBeDisabled();
  await shot(page, 'assistant-status');

  const link = page.getByRole('link', { name: 'Open live map' });
  await expect(link).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/on time|instead of/).first()).toBeVisible();
  await expect(page.getByLabel('Message')).toBeEnabled();
  await expect(page.getByLabel('Message')).toBeFocused();
  await shot(page, 'assistant-answer');
  await link.click();
  await expect(page).toHaveURL(/\/track\/[0-9a-f-]+$/);
});

test('conversation survives reload and clears', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await page.reload();
  await expect(page.getByText('Where is my parcel?')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible();

  await page.getByRole('button', { name: 'Clear chat' }).click();
  await expect(page.getByRole('button', { name: 'Keep chat' })).toBeFocused();
  await shot(page, 'assistant-clear');
  await page.getByRole('dialog').getByRole('button', { name: 'Clear chat' }).click();
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
});

test('non-demo user sees demo-only screen', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await page.goto('/assistant');
  await expect(page.getByRole('heading', { name: 'The assistant is available in the demo' })).toBeVisible();
  await expect(page.getByLabel('Message')).toHaveCount(0);
  await shot(page, 'assistant-demo-only');
  await page.getByRole('button', { name: 'Back to home' }).click();
  await expect(page).toHaveURL('/home');
});

test('limit disables input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 429, json: { message: "You've used today's messages", code: 'assistant_user_limit' } }));
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText("You've used today's messages")).toBeVisible();
  await expect(page.getByLabel('Message')).toBeDisabled();
  await expect(page.getByLabel('Message')).toHaveAttribute('placeholder', "You've used today's messages");
  await shot(page, 'assistant-limit');
});

test('a failed answer offers Try again', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_failed","message":"Something went wrong, try again"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('Something went wrong', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-error');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('Where is my parcel?')).toHaveCount(1);
});

test('ask about this order from tracking', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const [order] = (await (await page.request.get('/api/orders')).json()).filter((o: { status: string }) => o.status === 'in_progress');
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  await shot(page, 'assistant-entry-tracking');
  await page.getByRole('link', { name: 'Ask about this order' }).click();
  await expect(page).toHaveURL(/\/assistant\?q=/);
  await expect(page.getByLabel('Message')).toHaveValue(`Where is my parcel ${order.trackingNumber}?`);
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible(); // prefilled, not sent
});

test('an answer cut off mid-stream keeps the partial text and Try again leaves one question', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) => r.fulfill({
    status: 200,
    contentType: 'text/event-stream',
    body: 'event: delta\r\ndata: {"text":"Your parcel is"}\r\n\r\nevent: error\r\ndata: {"code":"assistant_failed","message":"Something went wrong, try again"}\r\n\r\n',
  }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('Your parcel is', { exact: true })).toBeVisible();
  await expect(page.getByText('The answer was cut off.')).toBeVisible();
  await expect(page.getByText('Your question was not saved')).toHaveCount(0);
  await shot(page, 'assistant-cut-off');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('Where is my parcel?')).toHaveCount(1);
  await expect(page.getByText('Your parcel is', { exact: true })).toHaveCount(0);
});

test('a busy or rate-limited error after text still says the answer was cut off', async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) => r.fulfill({
    status: 200,
    contentType: 'text/event-stream',
    body: 'event: delta\r\ndata: {"text":"Your parcel is"}\r\n\r\nevent: error\r\ndata: {"code":"assistant_overloaded","message":"The assistant is busy right now — try again in a minute"}\r\n\r\n',
  }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('The answer was cut off.')).toBeVisible();
  await expect(page.getByText('The assistant is busy right now')).toHaveCount(0);
});

test('a per-minute model limit shows a notice and keeps the input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_rate_limited","message":"Too many questions right now — try again in a minute"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText('Too many questions right now — try again in a minute')).toBeVisible();
  await expect(page.getByText('Your daily limit resets tomorrow.')).toHaveCount(0);
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-rate-limited');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
});

test('a busy model shows a notice and keeps the input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_overloaded","message":"The assistant is busy right now — try again in a minute"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText('The assistant is busy right now — try again in a minute')).toBeVisible();
  await expect(page.getByText('Your daily limit resets tomorrow.')).toHaveCount(0);
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-overloaded');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
});

// M6: the confirmation card (scripted model: "address" and "cancel" propose, "yes" only points to the button).
const ADDRESS = 'Change the address of my unpaid order to 26 Wall St';
const card = (page: Page, name: RegExp | string) => page.getByRole('region', { name });
const wait = { timeout: 30_000 };

test('change an address in the chat: the card, the button, the new total in the payment sheet', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, ADDRESS);
  const c = card(page, /^Address change, order /);
  await expect(c).toBeVisible(wait);
  await expect(page.getByLabel('Message')).toBeFocused(); // the card does not take focus from the input
  await expect(page.getByRole('status').filter({ hasText: 'Address change, order' })).toBeAttached(); // read out by the live region
  await expect(c.getByText('Only a button confirms this. Writing “yes” in the chat does nothing.')).toBeVisible();
  await expect(c.getByText('Flight time')).toBeVisible();
  await expect(c.getByRole('button', { name: 'Keep as is' })).toBeEnabled();
  await shot(page, 'assistant-card-address');
  const total = (await c.getByText('Total', { exact: true }).locator('..').locator('span').nth(2).textContent())!;

  await c.getByRole('button', { name: 'Change address' }).click();
  await expect(c.getByRole('status')).toContainText('Address changed');
  await expect(c.getByRole('status')).toContainText(`New total ${total}`);
  await expect(c.getByRole('button')).toHaveCount(0);
  await expect(page.getByText(/^Done\. .* now goes to 26 Wall St/).first()).toBeAttached(); // the result message the server adds
  await page.reload();
  await expect(c.getByRole('status')).toContainText('Address changed'); // stored with its result

  await page.goto('/home');
  await page.getByRole('button', { name: /^Pay / }).first().click();
  await expect(page.getByRole('dialog', { name: 'Payment' }).getByRole('button', { name: `Pay ${total}` })).toBeVisible();
});

test('a fast double click sends one change; typing "yes" changes nothing', async ({ page }) => {
  await tryDemo(page);
  const presses: string[] = [];
  await page.route('**/api/assistant/actions/*', (r) => { presses.push(r.request().postData()!); return r.continue(); });
  await page.goto('/assistant');
  await send(page, ADDRESS);
  const c = card(page, /^Address change, order /);
  await expect(c).toBeVisible(wait);
  await send(page, 'yes');
  await expect(page.getByText('Press the button on the card', { exact: false }).last()).toBeVisible(wait);
  await expect(c.getByRole('button', { name: 'Change address' })).toBeEnabled(); // still waiting
  expect(presses).toEqual([]);

  await c.getByRole('button', { name: 'Change address' }).dblclick();
  await expect(c.getByRole('status')).toContainText('Address changed');
  expect(presses).toEqual(['{"confirm":true}']);
});

test('reload with an open card, then confirm it; "Keep as is" changes nothing', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, ADDRESS);
  await expect(card(page, /^Address change, order /)).toBeVisible(wait);
  await page.reload();
  const c = card(page, /^Address change, order /);
  await c.getByRole('button', { name: 'Keep as is' }).click();
  await expect(c.getByRole('status')).toContainText('Kept as is');
  await expect(c.getByRole('status')).toContainText('Nothing was changed.');
  await expect(c.getByRole('button')).toHaveCount(0);
  await page.reload();
  await expect(c.getByRole('status')).toContainText('Kept as is');
});

test('cancel two waiting orders with one button: two refunds in the transactions', { tag: '@screens' }, async ({ page }) => {
  test.slow();
  const { cardId } = await newDemo(page);
  const first = await newOrder(page, { cardId });
  const second = await newOrder(page, { cardId });
  planOrder(first.id, 600, 600);
  planOrder(second.id, 1200, 600);
  await page.goto('/assistant');
  await send(page, 'Cancel my orders');
  const c = card(page, 'Cancel 2 orders');
  await expect(c).toBeVisible(wait);
  await expect(c.getByText('Total refund')).toBeVisible();
  await expect(c.getByText('Full refund to the card you paid with.')).toBeVisible();
  await shot(page, 'assistant-card-cancel');

  await c.getByRole('button', { name: 'Cancel 2 orders' }).click();
  await expect(c.getByRole('status')).toContainText('2 orders cancelled', wait);
  await expect(c.getByText(/^Cancelled · \$/)).toHaveCount(2);
  await shot(page, 'assistant-card-cancel-done');

  await page.goto('/transactions');
  for (const o of [first, second]) {
    await expect(page.getByRole('listitem').filter({ hasText: o.trackingNumber }).filter({ hasText: 'Refund' }).first()).toContainText('Refunded');
  }
});

test('cancel an unpaid order in the chat: nothing charged, no refund', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Cancel my unpaid order');
  const c = card(page, /^Cancel order /);
  await expect(c).toBeVisible(wait);
  await expect(c.getByText('Not paid')).toBeVisible();
  await expect(c.getByText('No refund')).toBeVisible();
  await expect(c.getByText('Refund', { exact: true })).toHaveCount(0);
  await expect(c.getByText('Full refund to the card you paid with.')).toHaveCount(0);
  await shot(page, 'assistant-card-cancel-unpaid');

  await c.getByRole('button', { name: 'Cancel order' }).click();
  await expect(c.getByRole('status')).toContainText('Order cancelled', wait);
  await expect(c.getByRole('status')).toContainText('Nothing was charged.');
  await expect(page.getByText(/^Done\. \w+ is cancelled\.$/).first()).toBeAttached(); // no refund in the result message
});

const stored = (id: string, minutesAgo: number, status: string, expiresInSeconds = 0) => ({
  id: `m-${id}`, role: 'assistant', text: 'Press the button on the card to confirm.', button: null, sources: [],
  createdAt: new Date(Date.now() - minutesAgo * 60_000).toISOString(),
  action: {
    id: `a-${id}`, kind: 'change_address', status, lines: [], message: null, expiresInSeconds,
    card: { title: 'Address change', orderId: 'o1', trackingNumber: 'FD554385773PW', shop: 'Colson Patisserie', category: 'food', from: '34 Worth St, New York', to: '26 Wall St, New York', now: { flightMinutes: 9, total: 24.84 }, new: { flightMinutes: 14, total: 29.35 }, takeoffInMinutes: 4 },
  },
});

test('the card: the waiting line, the last-minute timer, an expired card, sources', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const messages = [
    { id: 'u1', role: 'user', text: 'Can I cancel after takeoff?', button: null, sources: [], action: null, createdAt: new Date(Date.now() - 9 * 60_000).toISOString() },
    { id: 'u2', role: 'assistant', text: 'No. You can cancel only until the drone takes off.', button: null, sources: ['Weather and delays', 'Cancelling and refunds'], action: null, createdAt: new Date(Date.now() - 9 * 60_000).toISOString() },
    stored('old', 20, 'expired'),
    stored('new', 4.8, 'pending', 12),
  ];
  let gets = 0;
  await page.route('**/api/assistant/messages', (r) => { gets++; return r.fulfill({ json: messages }); }); // the server keeps saying "pending"
  await page.route('**/api/realtime/ticket', (r) => r.abort()); // no socket: its first tick would refetch the messages and change the count
  await page.clock.install();
  await page.goto('/assistant');
  await expect(page.getByText('From the rules: Weather and delays, Cancelling and refunds')).toBeVisible();
  const [old, open] = [page.getByRole('region', { name: /Address change/ }).first(), page.getByRole('region', { name: /Address change/ }).last()];
  await expect(old.getByRole('status')).toContainText('This request has expired');
  await expect(old.getByRole('button')).toHaveCount(0);
  await expect(old.getByRole('timer')).toHaveCount(0);
  await expect(open.getByText('All drones are busy. Takeoff in about 4 min.')).toBeVisible();
  await expect(open.getByRole('timer')).toContainText(/Expires in 0:[0-3]\d/);
  await shot(page, 'assistant-card-states');
  const before = gets;
  await page.clock.runFor(13_000); // the countdown ends here while the server still says "pending": no buttons, and no request
  await expect(open.getByRole('status').filter({ hasText: 'This request has expired' })).toBeVisible();
  await expect(open.getByRole('button')).toHaveCount(0);
  await page.clock.runFor(10_000);
  await expect(open.getByRole('button')).toHaveCount(0);
  expect(gets).toBe(before);
});

test('a question the rules do not cover shows no sources', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'What do the rules say about cats?');
  await expect(page.getByText('The rules do not mention this.')).toBeVisible(wait);
  await expect(page.getByText('From the rules')).toHaveCount(0);
});

test('a lost answer: the card reads its state again and keeps the buttons when nothing happened', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, ADDRESS);
  const c = card(page, /^Address change, order /);
  await expect(c).toBeVisible(wait);
  await page.route('**/api/assistant/actions/*', (r) => r.abort(), { times: 1 });
  await c.getByRole('button', { name: 'Change address' }).click();
  await expect(c.getByRole('alert')).toContainText('didn’t come through');
  await expect(c.getByRole('button', { name: 'Change address' })).toBeEnabled();
  await c.getByRole('button', { name: 'Change address' }).click();
  await expect(c.getByRole('status')).toContainText('Address changed');
});

test('sources are plain text under the answer', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const at = new Date().toISOString();
  await page.route('**/api/assistant/messages', (r) => r.fulfill({ json: [
    { id: 's1', role: 'user', text: 'What if it rains and my parcel is late?', button: null, sources: [], action: null, createdAt: at },
    { id: 's2', role: 'assistant', text: 'Drones do not fly in heavy rain or strong wind. The takeoff is moved, and you can cancel with a full refund while the drone is still at the shop.', button: null, sources: ['Weather and delays', 'Cancelling and refunds'], action: null, createdAt: at },
  ] }));
  await page.goto('/assistant');
  await expect(page.getByText('From the rules: Weather and delays, Cancelling and refunds')).toBeVisible();
  await expect(page.getByRole('link', { name: /Weather/ })).toHaveCount(0);
  await shot(page, 'assistant-sources');
});

test('both buttons are locked while the request runs', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, ADDRESS);
  const c = card(page, /^Address change, order /);
  await expect(c).toBeVisible(wait);
  let release!: () => void;
  const gate = new Promise<void>((res) => { release = res; });
  await page.route('**/api/assistant/actions/*', async (r) => { await gate; await r.continue(); });
  await c.getByRole('button', { name: 'Change address' }).click();
  await expect(c.getByRole('button', { name: 'Changing…' })).toBeDisabled();
  await expect(c.getByRole('button', { name: 'Keep as is' })).toBeDisabled();
  release();
  await expect(c.getByRole('status')).toContainText('Address changed');
});

// M6b: the add_to_cart card (scripted model: "paracetamol" lists the shops, "add" proposes the first offer).
test('add to cart: shops, the card, Confirm, the cart has it, Open cart', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const cartReads: string[] = []; // #335: the card states stored numbers, it never reads the live cart
  page.on('request', (r) => { if (new URL(r.url()).pathname === '/api/cart') cartReads.push(r.url()); });
  await page.goto('/assistant');
  await send(page, 'Is there paracetamol nearby?');
  await expect(page.getByText(/^Paracetamol 500 mg, 10 tablets: Seaport Drugstore \$/)).toBeVisible(wait);
  await send(page, 'Add one pack from the first one');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(c).toBeVisible(wait);
  await expect(c.getByText('Seaport Drugstore')).toBeVisible();
  await expect(c.getByText('10 tablets')).toBeVisible();
  await expect(c.getByText(/^1 × \$\d/)).toBeVisible();
  await expect(c.getByText('Not reserved until checkout.')).toBeVisible();
  await expect(c.getByText('Only a button confirms')).toHaveCount(0);
  await expect(c.locator('img')).toHaveJSProperty('complete', true);
  await expect(c).not.toContainText(/undefined|null/);
  await expect(c.getByRole('button', { name: 'Don’t add' })).toBeEnabled();
  await expect(page.getByRole('link', { name: 'Open cart' })).toHaveCount(0); // no pill before Confirm
  await shot(page, 'assistant-card-add-to-cart');

  await c.getByRole('button', { name: 'Add to cart' }).click();
  await expect(c.getByRole('status')).toContainText('Added to the cart', wait);
  await expect(c.getByRole('status')).toContainText('Your cart has 1 item from Seaport Drugstore. Nothing is reserved until checkout.', wait);
  await expect(c.getByRole('button')).toHaveCount(0);
  await shot(page, 'assistant-card-add-to-cart-done');
  await page.reload(); // from history: the same exact number
  await expect(card(page, 'Add to cart, Paracetamol 500 mg').getByRole('status')).toContainText('Your cart has 1 item from Seaport Drugstore. Nothing is reserved until checkout.', wait);
  expect(cartReads).toEqual([]);

  await c.getByRole('link', { name: 'Open cart' }).click();
  await expect(page).toHaveURL('/cart');
  await expect(page.getByRole('listitem').filter({ hasText: 'Paracetamol 500 mg' })).toBeVisible();
});

test('add to cart: a replace never shows the removed count as the new cart; each card keeps its own stored number', async ({ page }) => {
  await tryDemo(page);
  await addToCart(page, 'Ibuprofen 200 mg', '20 tablets', 'Meds Pharmacy', 3);
  await page.goto('/assistant');
  await send(page, 'Add one pack of paracetamol');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(c).toBeVisible(wait);
  await expect(c.getByText('Replaces your cart from Meds Pharmacy')).toBeVisible();
  await expect(c.getByText('3 items will be removed.')).toBeVisible();
  await c.getByRole('button', { name: 'Add to cart' }).click();
  const result = c.getByRole('status');
  await expect(result).toContainText('Added to the cart', wait);
  await expect(result).toHaveText(/Your cart has 1 item from Seaport Drugstore\. Nothing is reserved until checkout\./); // never "3 items"
  await expect(c).not.toContainText('3 items');

  // a second add of the same shop: each card keeps the number it stored, also after the cart changes and after a reload
  await send(page, 'Add one pack of paracetamol');
  const cards = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(cards).toHaveCount(2, wait);
  await cards.nth(1).getByRole('button', { name: 'Add to cart' }).click();
  await expect(cards.nth(1).getByRole('status')).toHaveText(/Your cart has 2 items from Seaport Drugstore\./, wait);
  await expect(cards.nth(0).getByRole('status')).toHaveText(/Your cart has 1 item from Seaport Drugstore\./);

  await cards.nth(1).getByRole('link', { name: 'Open cart' }).click();
  await expect(page).toHaveURL('/cart');
  await page.getByRole('button', { name: 'More' }).first().click();
  await expect(page.getByRole('group', { name: 'Quantity' }).first()).toContainText('3');
  await page.goBack();
  await expect(cards).toHaveCount(2, wait);
  await page.reload();
  await expect(cards.nth(0).getByRole('status')).toContainText('Your cart has 1 item from Seaport Drugstore.', wait);
  await expect(cards.nth(1).getByRole('status')).toContainText('Your cart has 2 items from Seaport Drugstore.');
});

test('add to cart: a fast double click adds once', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Add one pack of paracetamol');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(c).toBeVisible(wait);
  const posts: string[] = [];
  page.on('request', (r) => { if (r.method() === 'POST' && r.url().includes('/assistant/actions/')) posts.push(r.url()); });
  await c.getByRole('button', { name: 'Add to cart' }).dblclick();
  await expect(c.getByRole('status')).toContainText('Added to the cart', wait);
  expect(posts).toHaveLength(1);
  const cart = await (await page.request.get('/api/cart')).json();
  expect(cart.lines.map((l: { quantity: number }) => l.quantity)).toEqual([1]);
});

test('add to cart: "Don’t add" leaves the cart as it is', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Add one pack of paracetamol');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(c).toBeVisible(wait);
  await c.getByRole('button', { name: 'Don’t add' }).click();
  await expect(c.getByRole('status')).toContainText('Not added');
  await expect(c.getByRole('status')).toContainText('You chose not to add it. Your cart is unchanged.');
  expect((await (await page.request.get('/api/cart')).json()).lines).toHaveLength(0);
});

test('add to cart: the cart changed since the card, the server refuses and says so', async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Add one pack of paracetamol');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await expect(c).toBeVisible(wait);
  // another shop's product reaches the cart after the card was made (as a tab or a second device would do)
  await addToCart(page, 'Ibuprofen 200 mg', '20 tablets', 'Meds Pharmacy');
  await c.getByRole('button', { name: 'Add to cart' }).click();
  await expect(c.getByRole('status')).toContainText('Couldn’t add it', wait);
  await expect(c.getByRole('status')).toContainText('Your cart changed');
  await expect(c.getByRole('button')).toHaveCount(0);
});

const cartAction = (id: string, status: string, over: object = {}, lines: object[] = []) => ({
  id: `m-${id}`, role: 'assistant', text: 'Press “Add to cart” on the card to confirm.', button: null, sources: [],
  createdAt: new Date(Date.now() - 60_000).toISOString(),
  action: {
    id: `a-${id}`, kind: 'add_to_cart', status, lines, message: null, expiresInSeconds: 600,
    card: { title: 'Add to cart', product: 'Paracetamol 500 mg', variant: '20 tablets', shop: 'Meds Pharmacy', image: '/products/paracetamol-500-mg.jpg', price: 5.4, quantity: 2, total: 10.8, note: 'Not reserved until checkout', replacesCartFrom: null, ...over },
  },
});

test('add to cart card: replace notice, busy, a lost answer, declined, expired, refused, the Open cart pill', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const done = [{ orderId: null, ok: true, text: 'Your cart from Meds Pharmacy: 2 × Paracetamol 500 mg, 20 tablets. Goods $10.80.', amount: 10.8, items: 4 }];
  const old = done.map((l) => ({ orderId: l.orderId, ok: l.ok, text: l.text, amount: l.amount })); // stored before #335: no number
  const cartReads: string[] = [];
  const messages: object[] = [
    cartAction('replace', 'pending', { replacesCartFrom: 'American Eagle', replacesItems: 3 }),
    cartAction('replace1', 'pending', { replacesCartFrom: 'American Eagle', replacesItems: 1 }),
    cartAction('replaceold', 'pending', { replacesCartFrom: 'American Eagle' }),
    { id: 'b1', role: 'assistant', text: 'You have 4 items from Meds Pharmacy: goods $25.20. Checkout and payment are done on the cart screen.', button: { kind: 'cart', orderId: null }, sources: [], action: null, createdAt: new Date(Date.now() - 50_000).toISOString() },
    cartAction('declined', 'declined'),
    cartAction('expired', 'expired'),
    cartAction('refused', 'done', {}, [{ orderId: null, ok: false, text: 'Only 1 pack is left at this shop now. Ask me to search again.', amount: null }]),
    cartAction('done', 'done', {}, done),
    cartAction('doneone', 'done', {}, [{ ...done[0], items: 1 }]),
    cartAction('doneold', 'done', {}, old),
  ];
  page.on('request', (r) => { if (new URL(r.url()).pathname === '/api/cart') cartReads.push(r.url()); });
  await page.route('**/api/assistant/messages', (r) => r.fulfill({ json: messages }));
  await page.route('**/api/realtime/ticket', (r) => r.abort());
  await page.goto('/assistant');
  const cards = page.getByRole('region', { name: 'Add to cart, Paracetamol 500 mg' });
  const [replace, replace1, replaceOld, declined, expired, refused, ok, one, oldDone] = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => cards.nth(i));
  await expect(replace.getByText('Replaces your cart from American Eagle')).toBeVisible();
  await expect(replace.getByText('3 items will be removed.')).toBeVisible();
  await expect(replace1.getByText('1 item will be removed.')).toBeVisible();
  await expect(replaceOld.getByText('Its items will be removed.')).toBeVisible();
  await expect(declined.getByRole('status')).toContainText('You chose not to add it. Your cart is unchanged.');
  await expect(expired.getByRole('status')).toContainText('Ask again and I will make a new one.');
  await expect(refused.getByRole('status')).toContainText('Only 1 pack is left at this shop now. Ask me to search again.');
  await expect(ok.getByRole('status')).toContainText('Your cart has 4 items from Meds Pharmacy. Nothing is reserved until checkout.');
  await expect(one.getByRole('status')).toContainText('Your cart has 1 item from Meds Pharmacy.');
  await expect(oldDone.getByRole('status')).toContainText('Added from Meds Pharmacy. Nothing is reserved until checkout.'); // before #335: no number
  expect(cartReads).toEqual([]);
  await expect(ok.getByRole('link', { name: 'Open cart' })).toHaveAttribute('href', '/cart');
  await expect(page.getByRole('link', { name: 'Open cart' }).first()).toHaveAttribute('href', '/cart');
  await shot(page, 'assistant-card-add-to-cart-states');
  await replace.scrollIntoViewIfNeeded();
  await shot(page, 'assistant-card-add-to-cart-replace');
});

test('add to cart card: a slow answer shows Adding…, a lost answer says so and the buttons come back', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const messages = [cartAction('w', 'pending')];
  await page.route('**/api/cart', (r) => r.fulfill({ json: { shop: null, lines: [], goodsTotal: 0, fits: true } }));
  await page.route('**/api/assistant/messages', (r) => r.fulfill({ json: messages }));
  await page.route('**/api/realtime/ticket', (r) => r.abort());
  let release!: () => void;
  const gate = new Promise<void>((res) => { release = res; });
  await page.route('**/api/assistant/actions/*', async (r) => { await gate; await r.abort('connectionreset'); });
  await page.goto('/assistant');
  const c = card(page, 'Add to cart, Paracetamol 500 mg');
  await c.getByRole('button', { name: 'Add to cart' }).click();
  await expect(c.getByRole('button', { name: 'Adding…' })).toBeDisabled();
  await expect(c.getByRole('button', { name: 'Don’t add' })).toBeDisabled();
  await shot(page, 'assistant-card-add-to-cart-busy');
  release();
  await expect(c.getByRole('alert')).toContainText('The answer didn’t come through');
  await shot(page, 'assistant-card-add-to-cart-lost');
  await expect(c.getByRole('button', { name: 'Add to cart' })).toBeEnabled();
});
