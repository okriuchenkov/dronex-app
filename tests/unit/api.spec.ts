import { expect, test } from '@playwright/test';

import {
  addCard, saveCardChanges, getOrder, listCards, listHistory, listOrders, matchesQuery, payOrder, quote, resetStore, subscribeTracking,
  type Order, type Promo, type TrackingUpdate,
} from '@/api';

test.beforeEach(resetStore);

test('pay moves order to in_progress once', async () => {
  const [o] = await listOrders('awaiting_payment');
  await payOrder(o.id, { cardId: 'card-1', cvv: '123' });
  expect((await getOrder(o.id)).status).toBe('in_progress');
  await expect(payOrder(o.id, { cardId: 'card-1', cvv: '123' })).rejects.toMatchObject({ status: 409 });
});

test('double pay of the same order succeeds once', async () => {
  const [o] = await listOrders('awaiting_payment');
  const results = await Promise.allSettled([
    payOrder(o.id, { cardId: 'card-1', cvv: '123' }),
    payOrder(o.id, { cardId: 'card-1', cvv: '123' }),
  ]);
  expect(results.map((r) => r.status).sort()).toEqual(['fulfilled', 'rejected']);
});

test('quote applies promo to amount only', async () => {
  const [o] = await listOrders('awaiting_payment');
  expect(quote(o)).toEqual({ amount: 22, discount: 0, taxes: 2.84, total: 24.84 });
  expect(quote(o, { discountPercent: 20 } as Promo).total).toBe(20.44);
});

test('addCard keeps only last4', async () => {
  const card = await addCard({ holder: 'Julia Mayer', number: '4242 4242 4242 4242', exp: '12/30', cvv: '123' });
  expect(card).toMatchObject({ brand: 'visa', last4: '4242' });
  expect(JSON.stringify(await listCards())).not.toContain('4242424242424242');
  await expect(addCard({ holder: 'J', number: '4242 4242 4242 4241', exp: '12/30', cvv: '123' })).rejects.toMatchObject({ status: 400 });
  await expect(addCard({ holder: 'J', number: '4242424242424242', exp: '01/20', cvv: '123' })).rejects.toMatchObject({ status: 400 });
  await expect(addCard({ holder: 'J', number: '4242424242424242', exp: '12/30', cvv: '12' })).rejects.toMatchObject({ status: 400 });
});

test('matchesQuery trims and ignores case', () => {
  expect(matchesQuery({ trackingNumber: 'FG345633445PN' } as Order, ' fg3456 ')).toBe(true);
});

test('tracking runs stages to delivered', async () => {
  process.env.NEXT_PUBLIC_TRACKING_DURATION_MS = '2000';
  const [o] = await listOrders('in_progress');
  const updates: TrackingUpdate[] = [];
  let done: () => void;
  const finished = new Promise<void>((r) => (done = r));
  const stop = subscribeTracking(o.id, (u) => { updates.push(u); if (u.stage === 'delivered') done(); });
  await finished;
  stop();
  delete process.env.NEXT_PUBLIC_TRACKING_DURATION_MS;
  expect(updates[0]).toMatchObject({ stage: 'accepted', progress: 0 });
  expect(updates.at(-1)).toMatchObject({ stage: 'delivered', progress: 1 });
  expect(updates.at(-1)!.stages.every((s) => s.at)).toBe(true);
  expect((await getOrder(o.id)).status).toBe('delivered');
});

test('saveCardChanges can be retried after a partial failure (already removed card = 404 = ok)', async () => {
  const [a, b] = await listCards();
  await saveCardChanges([a.id]); // first save removed `a`, then failed on the next step
  await saveCardChanges([a.id, b.id]); // retry must not throw 404
  expect(await listCards()).toEqual([]);
});

test('listHistory: delivered only, newest first, search over all, paged', async () => {
  resetStore();
  const p1 = await listHistory({ limit: 10 });
  expect(p1.total).toBe(21);
  expect(p1.items).toHaveLength(10);
  const dates = p1.items.map((o) => o.createdAt);
  expect(dates).toEqual([...dates].sort().reverse());
  expect((await listHistory({ offset: 20 })).items).toHaveLength(1);
  expect((await listHistory({ query: ' colson ' })).total).toBe(5);
  expect((await listHistory({ query: 'zzz' })).items).toEqual([]);
});
