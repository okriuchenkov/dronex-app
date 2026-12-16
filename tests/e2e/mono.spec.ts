import { expect, test, type Page } from '@playwright/test';

import { newOrder, signUp } from '../helpers';

// plata by mono through the stand-in (tests/e2e/mono_stub.py): its webhooks come to the site's /api, i.e. through Next's
// proxy, so this also proves the proxy hands the raw body to the API unchanged (the signature is over those bytes).
// The screens (payment sheet, "Confirming payment…") are #138; here the API and the mono page only.

const statusOf = async (page: Page, id: string) => (await (await page.request.get(`/api/orders/${id}`)).json()).status;

async function invoice(page: Page, id: string): Promise<string> {
  const r = await page.request.post(`/api/orders/${id}/pay`, { data: { method: 'mono' } });
  expect(r.status()).toBe(200);
  return (await r.json()).pageUrl;
}

test('paid on the mono page: the signed webhook pays the order; cancel refunds through mono', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const pageUrl = await invoice(page, order.id);
  expect(await invoice(page, order.id)).toBe(pageUrl); // a second Pay: the same invoice
  expect(await statusOf(page, order.id)).toBe('payment_pending');

  await page.goto(pageUrl);
  await page.getByRole('button', { name: 'Pay' }).click();
  await expect(page).toHaveURL(`/order/${order.id}/paid`); // mono's redirectUrl (the screen itself is #138)
  await expect.poll(() => statusOf(page, order.id)).toBe('in_progress');

  // within the 30 s before departure
  const c = await page.request.post(`/api/orders/${order.id}/cancel`);
  expect(c.status()).toBe(200);
  expect((await c.json()).status).toBe('cancelling');
  await expect.poll(() => statusOf(page, order.id)).toBe('cancelled');
  const payments = await (await page.request.get('/api/payments')).json();
  expect(payments.map((p: { kind: string; status: string; cardLast4: string }) => [p.kind, p.status, p.cardLast4]))
    .toEqual([['refund', 'success', '4242'], ['payment', 'reversed', '4242']]);
});

test('declined on the mono page: the order can be paid again with a new invoice', async ({ page }) => {
  await signUp(page);
  const order = await newOrder(page);
  const pageUrl = await invoice(page, order.id);
  await page.goto(pageUrl);
  await page.getByRole('button', { name: 'Decline' }).click();
  await expect(page).toHaveURL(`/order/${order.id}/paid`);
  await expect.poll(() => statusOf(page, order.id)).toBe('awaiting_payment');
  const again = await invoice(page, order.id);
  expect(again).not.toBe(pageUrl);
});

test('a webhook without a valid signature changes nothing', async ({ page, request }) => {
  await signUp(page);
  const order = await newOrder(page);
  const pageUrl = await invoice(page, order.id);
  const invoiceId = pageUrl.split('/').pop();
  const forged = await request.post('/api/payments/mono/webhook', {
    data: { invoiceId, status: 'success', modifiedDate: new Date().toISOString() },
    headers: { 'x-sign': 'MEUCIQC/mVKhi8FKoayul2Mim3E2oaIOCNJk5dEXxTqbkeJSOQIgOM0hsW0qcP2H8iXy1aQYpmY0SJWEaWur7nQXlKDCFxA=' },
  });
  expect(forged.status()).toBe(400);
  expect(await statusOf(page, order.id)).toBe('payment_pending');
});
