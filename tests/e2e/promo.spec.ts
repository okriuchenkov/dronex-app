import { expect, test, type Page, type WebSocketRoute } from '@playwright/test';

import { demoOrderId, loginAs, newCard, newOrder, payBodies, shot, signUp, silentSocket } from '../helpers';

const section = (page: Page, name: string) => page.locator('section', { has: page.getByRole('heading', { name }) });

test('promos from the server; another shop\'s promo is not applied; a promo used meanwhile is refused in words; a used promo is not offered again', { tag: '@screens' }, async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signUp(page);
  const card = await newCard(page);
  await newOrder(page);
  const order = await newOrder(page); // both are American Eagle orders: the promo screen asks which one (#246)
  await page.goto('/home');

  await page.getByRole('link', { name: 'Promo' }).click();
  await expect(page).toHaveURL('/promo');
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Promo' })).toHaveAttribute('aria-current', 'page');

  const promos = page.getByRole('listitem');
  await expect(promos).toHaveCount(3);
  for (const [i, [shop, title]] of [['American Eagle', '-20% on delivery'], ['DXL', '-5% on delivery'], ['Samsung Service Center', '-20% on delivery']].entries()) {
    await expect(promos.nth(i)).toContainText(shop);
    await expect(promos.nth(i)).toContainText(title);
    await expect(promos.nth(i)).toContainText(/\d{2}\/\d{2}\/\d{4} - \d{2}\/\d{2}\/\d{4}/);
  }
  // every promo logo actually loads
  for (const img of await page.locator('main img').all()) await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  await shot(page, 'promo');

  // #242: a promo is for its own shop's orders: no sheet for another shop's promo, and the server refuses it too
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await page.getByRole('button', { name: /Samsung/ }).click();
  await expect(page.locator('main p[role=status]')).toHaveText('No Samsung Service Center orders awaiting payment');
  await expect(sheet).toBeHidden();
  await shot(page, 'promo-other-shop');
  const list: { id: string; shop: string }[] = await (await page.request.get('/api/promos')).json();
  const refused = await page.request.post(`/api/orders/${order.id}/pay`, { data: { cardId: card.id, promoId: list.find((p) => p.shop === 'Samsung Service Center')!.id } });
  expect([refused.status(), (await refused.json()).message]).toEqual([422, 'This promo is for another shop']);

  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.locator('main p[role=status]')).toHaveText('');
  await page.getByRole('dialog', { name: 'Choose an order' }).getByRole('button', { name: new RegExp(order.trackingNumber) }).click();
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText(`**** ${card.last4}`)).toBeVisible();
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeVisible();

  // the same promo spent on the other order in another tab: the server says no, the sheet says why
  const promoId = list.find((p) => p.shop === 'American Eagle')!.id;
  const [first] = (await (await page.request.get('/api/orders')).json()).filter((o: { id: string }) => o.id !== order.id);
  expect((await page.request.post(`/api/orders/${first.id}/pay`, { data: { cardId: card.id, promoId } })).status()).toBe(200);
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await sheet.locator('button[type=submit]').click();
  await expect(sheet.getByRole('alert')).toHaveText('Promo already used');
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();

  await page.reload();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.getByText('Promo already used')).toBeVisible();
  await expect(sheet).toBeHidden();
  expect(errors).toEqual([]);
});

test('Promocode in the home payment sheet leads to /promo with the order', async ({ page }) => {
  await loginAs(page);
  await page.goto('/home');
  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  await page.getByRole('dialog', { name: 'Payment' }).getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL(`/promo?order=${await demoOrderId(page, 'FD554385773PW')}`);
  await expect(page.getByRole('heading', { name: 'Promos' })).toBeVisible();
  await expect(page.getByRole('main')).toContainText('Promo for orderFD554385773PW · American Eagle');
});

const status = (page: Page) => page.locator('main p[role=status]');
const others = (page: Page) => page.getByRole('heading', { name: 'Not for this order' });

// #246: the promo goes to the order whose sheet the user came from, not to the newest order of the shop.
test('from the sheet of the older of two orders: its shop\'s promo pays that order; another shop\'s promo opens nothing and says why; Back reopens the sheet', { tag: '@screens' }, async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signUp(page);
  await newCard(page);
  const older = await newOrder(page);
  const newer = await newOrder(page); // same shop (American Eagle), newer: the old screen would have picked it
  await silentSocket(page); // the first tick refetches the orders: the cards are disabled meanwhile, and one focused just then loses the focus before Enter
  await page.goto('/home');
  await page.getByRole('button', { name: `Pay ${older.trackingNumber}` }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet).toContainText(`${older.trackingNumber} · American Eagle`); // the order line under "Payment"
  await shot(page, 'payment-order-line');
  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL(`/promo?order=${older.id}`);
  await expect(sheet).toBeHidden();

  await expect(page.getByRole('main')).toContainText(`Promo for order${older.trackingNumber} · American Eagle`);
  await expect(page.getByRole('link', { name: /Notifications/ })).toHaveCount(0); // Back instead of the bell
  await expect(others(page)).toBeVisible();
  // the order's shop first, with the link mark; the others below, without it, focusable and marked as unavailable
  const cards = page.getByRole('main').getByRole('button');
  await expect(cards).toHaveCount(3);
  await expect(cards.nth(0)).toContainText('American Eagle');
  await expect(cards.nth(0)).not.toHaveAttribute('aria-disabled');
  for (const i of [1, 2]) await expect(cards.nth(i)).toHaveAttribute('aria-disabled', 'true');
  await expect(page.getByTestId('promo-link')).toHaveCount(1);
  await shot(page, 'promo-for-order');

  // another shop's promo: no sheet, the reason in the status line; reachable from the keyboard
  await cards.nth(1).focus();
  await page.keyboard.press('Enter');
  await expect(status(page)).toHaveText(`This promo is for DXL orders. Order ${older.trackingNumber} is from American Eagle.`);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await shot(page, 'promo-not-for-order');

  // Back: the same order's sheet, without a promo
  await page.getByRole('button', { name: 'Back' }).click();
  await expect(sheet).toContainText(older.trackingNumber);
  await expect(sheet.getByRole('link', { name: 'Promocode' })).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeHidden();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();

  await cards.nth(0).click();
  await expect(status(page)).toHaveText('');
  await expect(sheet).toContainText(`${older.trackingNumber} · American Eagle`);
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeVisible();
  await shot(page, 'promo-for-order-payment');
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  // the orders are refetched after the payment: a tap meanwhile waits for the answer and is applied to the fresh list (the old one still has the paid order)
  const slow = '**/api/orders?status=awaiting_payment';
  await page.route(slow, async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.continue(); });
  await sheet.locator('button[type=submit]').click();
  await expect(sheet).toBeHidden();
  await cards.nth(0).click();
  await expect(status(page)).toHaveText('Promo already used'); // after the answer: the old list would have opened a sheet for the paid order
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.unroute(slow);

  const paid = await (await page.request.get(`/api/orders/${older.id}`)).json();
  expect(paid.status).not.toBe('awaiting_payment');
  expect(paid.discount).toBeGreaterThan(0);
  expect((await (await page.request.get(`/api/orders/${newer.id}`)).json()).status).toBe('awaiting_payment');

  // the order is paid: its id in the address is no longer a hint, the screen is the tab-bar one; the spent promo is tagged
  await expect(page.getByRole('link', { name: /Notifications/ })).toBeVisible();
  await expect(others(page)).toBeHidden();
  await expect(cards.nth(0)).toContainText('Used');
  await shot(page, 'promo-used');
  await cards.nth(0).click();
  await expect(status(page)).toHaveText('Promo already used');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('from the tab bar: one unpaid order of the shop opens its sheet, two ask which order', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const older = await newOrder(page);
  const newer = await newOrder(page);
  const dxl = await newOrder(page, undefined, 'DXL');
  await page.goto('/promo');
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  const choice = page.getByRole('dialog', { name: 'Choose an order' });

  await page.getByRole('button', { name: /DXL/ }).click();
  await expect(sheet).toContainText(`${dxl.trackingNumber} · DXL`);
  await expect(sheet.getByText('DXL -5% on delivery')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toBeHidden();

  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(choice).toContainText('American Eagle -20% on delivery');
  await expect(sheet).toBeHidden();
  const usd = (o: { goods: number; amount: number; taxes: number }) => `$${(o.goods + o.amount + o.taxes).toFixed(2)}`;
  const rows = choice.getByRole('button');
  await expect(rows).toHaveCount(2); // newest first, the total before the discount
  await expect(rows.nth(0)).toHaveAccessibleName(`${newer.trackingNumber}, American Eagle, ${usd(newer)}`);
  await expect(rows.nth(1)).toHaveAccessibleName(`${older.trackingNumber}, American Eagle, ${usd(older)}`);
  await shot(page, 'promo-choose-order');
  await page.keyboard.press('Tab'); // rows are reachable from the keyboard inside the dialog
  await expect(rows.nth(0).or(rows.nth(1)).and(page.locator(':focus'))).toHaveCount(1);

  // closing applies nothing
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);

  await page.getByRole('button', { name: /American Eagle/ }).click();
  await rows.nth(1).click();
  await expect(choice).toBeHidden();
  await expect(sheet).toContainText(`${older.trackingNumber} · American Eagle`);
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('Discount:')).toBeVisible();
});

test('an order id in the address that is not the user\'s unpaid order is ignored; a shop without a promo says so', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const paid = await newOrder(page, { cardId: card.id });
  const shops: { name: string }[] = await (await page.request.get('/api/shops')).json();
  const promos: { shop: string }[] = await (await page.request.get('/api/promos')).json();
  const bare = await newOrder(page, undefined, shops.find((s) => !promos.some((p) => p.shop === s.name))!.name);

  for (const id of [paid.id, '00000000-0000-0000-0000-000000000000', 'nonsense']) {
    await page.goto(`/promo?order=${id}`);
    await expect(page.getByRole('main').getByRole('button')).toHaveCount(3);
    await expect(page.getByRole('link', { name: /Notifications/ })).toBeVisible();
    await expect(page.getByText('Promo for order')).toBeHidden();
    await expect(others(page)).toBeHidden();
    await expect(page.getByTestId('promo-link')).toHaveCount(3);
  }

  await page.goto(`/promo?order=${bare.id}`);
  await expect(page.getByText(`No promos for ${bare.shop} right now.`)).toBeVisible();
  await expect(page.getByRole('main').locator('[aria-disabled=true]')).toHaveCount(3);
  await shot(page, 'promo-none-for-shop');
});

// Pays the shared demo order: the 'demo-writes' project runs it once, after every test that reads the demo.
test('demo pays FD554385773PW with a promo: in flight, after a reload too; only card and promo ids are sent; the promo is spent', { tag: '@demo-writes' }, async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const bodies = payBodies(page);
  await loginAs(page);
  await page.goto('/home');

  await page.getByRole('button', { name: 'Pay FD554385773PW' }).click();
  await page.getByRole('dialog', { name: 'Payment' }).getByRole('link', { name: 'Promocode' }).click();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await sheet.getByRole('radio', { name: /Saved card/ }).check();
  await expect(sheet.getByText('**** 0055')).toBeVisible();
  await expect(sheet.getByText('American Eagle -20% on delivery')).toBeVisible();
  await expect(sheet.getByText('$22', { exact: true })).toBeVisible();
  await expect(sheet.getByText('−$4.40')).toBeVisible();
  await expect(sheet.getByText('$2.84')).toBeVisible();
  await expect(sheet.locator('dd').getByText('$18', { exact: true })).toBeVisible(); // goods; the promo discounts delivery only
  const pay = sheet.getByRole('button', { name: 'Pay $38.44' }); // 18 + 22 − 4.40 + 2.84
  await shot(page, 'promo-payment');
  await sheet.getByPlaceholder('Enter CVV').fill('123');
  await pay.dblclick();
  await expect(sheet).toBeHidden();

  expect(bodies).toHaveLength(1);
  expect(Object.keys(bodies[0] as object).sort()).toEqual(['cardId', 'method', 'promoId', 'version']); // no CVV

  await page.reload();
  await page.getByRole('button', { name: /American Eagle/ }).click();
  await expect(page.getByText('Promo already used')).toBeVisible();

  await page.goto('/home');
  for (let i = 0; i < 2; i++) {
    await expect(section(page, 'Current activity').getByText('FD554385773PW')).toBeVisible();
    await expect(section(page, 'Expecting payment').getByText('All paid')).toBeVisible();
    await page.reload();
  }

  await page.getByRole('button', { name: 'Track FD554385773PW' }).click();
  await expect(page).toHaveURL(`/track/${await demoOrderId(page, 'FD554385773PW')}`);
  await expect(page.locator('[aria-current="step"]')).toContainText('Accepted');
  // runs after every other test: nothing else changed Julia's cards (journey adds its card to a fresh user)
  expect(await (await page.request.get('/api/cards')).json()).toHaveLength(2);
  expect(errors).toEqual([]);
});

// A realtime message refetches the unpaid orders; a tap while that runs must not be lost (the cards used to be disabled meanwhile).
test('a tap on a promo during a background refetch still opens the payment sheet', async ({ page }) => {
  await signUp(page);
  await newCard(page);
  const order = await newOrder(page);
  let socket: WebSocketRoute | undefined;
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => { socket = ws; });
  await page.goto('/promo');
  const card = page.getByRole('button', { name: /American Eagle/ });
  await expect(card).toBeVisible();
  await expect.poll(() => socket).toBeTruthy(); // the socket is connected
  // hold the refetch of the unpaid orders open, so the tap lands while it runs
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  const refetch = page.waitForRequest((r) => r.url().includes('/api/orders?status=awaiting_payment'));
  await page.route('**/api/orders?status=awaiting_payment', async (r) => { await held; await r.continue(); });
  socket!.send(JSON.stringify({ type: 'delivered', orderId: 'x', trackingNumber: 'x' }));
  await refetch;
  await card.click({ force: true }); // a finger does not wait for the button to be enabled
  release();
  await expect(page.getByRole('dialog', { name: 'Payment' })).toContainText(order.trackingNumber);
});

// The stale list still holds an order that was just paid: a tap during the refetch must not open a sheet for it.
test('a tap during a refetch is not applied to the stale list with a just-paid order', async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  const order = await newOrder(page);
  let socket: WebSocketRoute | undefined;
  await page.routeWebSocket(/\/ws\?ticket=/, (ws) => { socket = ws; });
  await page.goto('/promo');
  const tile = page.getByRole('button', { name: /American Eagle/ });
  await expect(tile).toBeVisible();
  await expect.poll(() => socket).toBeTruthy();
  expect((await page.request.post(`/api/orders/${order.id}/pay`, { data: { cardId: card.id } })).status()).toBe(200); // the page does not know yet
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  const refetch = page.waitForRequest((r) => r.url().includes('/api/orders?status=awaiting_payment'));
  await page.route('**/api/orders?status=awaiting_payment', async (r) => { await held; await r.continue(); });
  socket!.send(JSON.stringify({ type: 'delivered', orderId: 'x', trackingNumber: 'x' }));
  await refetch;
  await tile.click({ force: true });
  await page.waitForTimeout(300); // the old list would have opened the sheet by now
  await expect(page.getByRole('dialog')).toHaveCount(0);
  release();
  await expect(status(page)).toHaveText('No American Eagle orders awaiting payment');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
