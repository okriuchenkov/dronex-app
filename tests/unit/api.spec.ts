import { expect, test } from '@playwright/test';

import {
  addCard, saveCardChanges, listCards, listHistory, matchesQuery, payOrder, quote, resetStore, subscribeTracking,
  type Order, type Promo, type TrackingUpdate,
} from '@/api';

test.beforeEach(resetStore);

// fetch stub: answers each call with the next body, records what was sent.
function stubFetch(...bodies: unknown[]) {
  const sent: { url: string; method?: string; body?: string }[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    sent.push({ url, method: init?.method, body: init?.body as string | undefined });
    return new Response(JSON.stringify(bodies.shift()), { status: 200 });
  }) as typeof fetch;
  return { sent, restore: () => void (globalThis.fetch = real) };
}

test('payOrder checks the CVV here and sends only cardId (+ promoId when chosen)', async () => {
  const { sent, restore } = stubFetch({ id: 'o1', status: 'in_progress' }, { id: 'o2', status: 'in_progress' });
  try {
    await expect(payOrder('o1', { cardId: 'c1', cvv: '12' })).rejects.toMatchObject({ field: 'cvv' });
    await payOrder('o1', { cardId: 'c1', cvv: '123' });
    await payOrder('o2', { cardId: 'c1', cvv: '1234', promoId: 'p1' });
  } finally {
    restore();
  }
  expect(sent).toEqual([
    { url: '/api/orders/o1/pay', method: 'POST', body: '{"cardId":"c1"}' },
    { url: '/api/orders/o2/pay', method: 'POST', body: '{"cardId":"c1","promoId":"p1"}' },
  ]);
});

test('quote applies promo to amount only', () => {
  const o = { amount: 22, taxes: 2.84 } as Order;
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

test('tracking: position from the browser clock, stage from the server, asks again when the next stage is due', async () => {
  // Manual clock and interval: no real waiting. Flight of 100 s from t0 along a straight 2-point route.
  const t0 = Date.parse('2026-12-15T10:00:00Z');
  const at = (s: number) => new Date(t0 + s * 1000).toISOString();
  const tracking = (stage: string, reached: number[]) => ({
    orderId: 'o1', route: [[0, 0], [10, 0]], paidAt: at(0), durationS: 100, eta: at(100), stage,
    stages: (['accepted', 'sent', 'arriving', 'delivered'] as const).slice(0, reached.length).map((s, i) => ({ stage: s, at: at(reached[i]) })),
  });
  const { sent, restore } = stubFetch(tracking('accepted', [0]), tracking('sent', [0, 5]), tracking('delivered', [0, 5, 70, 100]));
  const real = { now: Date.now, setInterval, clearInterval };
  let now = t0 + 1000;
  let tick = () => {};
  Date.now = () => now;
  globalThis.setInterval = ((fn: () => void) => ((tick = fn), 0)) as unknown as typeof setInterval;
  globalThis.clearInterval = (() => (tick = () => {})) as typeof clearInterval;
  const flush = () => new Promise((r) => setTimeout(r, 0));
  const updates: TrackingUpdate[] = [];
  try {
    const stop = subscribeTracking('o1', (u) => updates.push(u));
    await flush(); // 1st answer: accepted, 1 % of the way
    now = t0 + 50_000; tick(); await flush(); // 50 %: past "sent" (5 %) → asked again → sent
    now = t0 + 60_000; tick(); await flush(); // "arriving" (70 %) not due yet: no request
    now = t0 + 100_000; tick(); await flush(); // the end → asked again → delivered, timer stops
    tick();
    stop();
  } finally {
    Object.assign(globalThis, { setInterval: real.setInterval, clearInterval: real.clearInterval });
    Date.now = real.now;
    restore();
  }
  expect(sent.map((r) => r.url)).toEqual(Array(3).fill('/api/orders/o1/tracking'));
  expect(updates.map((u) => [u.stage, u.progress])).toEqual([
    ['accepted', 0.01], ['accepted', 0.5], ['sent', 0.5], ['sent', 0.6], ['sent', 1], ['delivered', 1],
  ]);
  expect(updates[1].position).toEqual([5, 0]);
  expect(updates.at(-1)!.position).toEqual([10, 0]);
  expect(updates.at(-1)!.stages.map((s) => s.at)).toEqual([at(0), at(5), at(70), at(100)]);
  expect(updates[0].stages.map((s) => s.at)).toEqual([at(0), undefined, undefined, undefined]);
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
