import { expect, test } from '@playwright/test';

import {
  addCard, saveCardChanges, getOrder, listHistory, listOrders, matchesQuery, payOrder, quote, resetStore, subscribeTracking,
  type Order, type Promo, type TrackingUpdate,
} from '@/api';
import { detectBrand, isValidCardNumber } from '@/api/cards';
import { smoothRoute } from '@/api/fixtures/route';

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

// Card calls go to the API: fetch is replaced and records what would leave the browser.
async function withFetch(reply: (method: string, url: string) => number, run: () => Promise<void>) {
  const calls: { method: string; url: string; body?: string }[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    calls.push({ method, url, body: init.body as string | undefined });
    const status = reply(method, url);
    return new Response(status === 204 ? null : JSON.stringify({ id: 'c1', message: 'Card not found' }), { status });
  }) as typeof fetch;
  try {
    await run();
  } finally {
    globalThis.fetch = real;
  }
  return calls;
}

test('addCard checks the number, expiry, CVV and name in the browser and sends only holder, brand, last4, exp', async () => {
  const calls = await withFetch(() => 201, async () => {
    const bad = [
      { number: '4242 4242 4242 4241' }, { exp: '01/20' }, { cvv: '12' }, { holder: ' ' }, { holder: '4242 4242 4242 4242' },
    ];
    for (const b of bad) {
      await expect(addCard({ holder: 'Julia Mayer', number: '4242424242424242', exp: '12/30', cvv: '123', ...b })).rejects.toMatchObject({ status: 400 });
    }
    await addCard({ holder: ' Julia Mayer ', number: '5555 5555 5555 4444', exp: '12/30', cvv: '123' });
  });
  expect(calls).toHaveLength(1); // nothing leaves the browser while a check fails
  expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/cards' });
  expect(JSON.parse(calls[0].body!)).toEqual({ holder: 'Julia Mayer', brand: 'mastercard', last4: '4444', exp: '12/30' });
});

test('matchesQuery trims and ignores case', () => {
  expect(matchesQuery({ trackingNumber: 'FG345633445PN' } as Order, ' fg3456 ')).toBe(true);
});

test('tracking runs stages to delivered', async () => {
  const [o] = await listOrders('in_progress');
  // Manual clock and interval: no real waiting, so machine load cannot change the result.
  const real = { now: Date.now, setInterval, clearInterval };
  let now = 1_000_000;
  let tick = () => {};
  Date.now = () => now;
  globalThis.setInterval = ((fn: () => void) => ((tick = fn), 0)) as unknown as typeof setInterval;
  globalThis.clearInterval = (() => (tick = () => {})) as typeof clearInterval;
  process.env.NEXT_PUBLIC_TRACKING_DURATION_MS = '2000';
  const updates: TrackingUpdate[] = [];
  try {
    const stop = subscribeTracking(o.id, (u) => updates.push(u));
    for (let i = 0; i < 3; i++) { now += 1000; tick(); } // 3rd tick: no-op, delivery at the 2nd cleared the interval
    stop();
  } finally {
    Object.assign(globalThis, { setInterval: real.setInterval, clearInterval: real.clearInterval });
    Date.now = real.now;
    delete process.env.NEXT_PUBLIC_TRACKING_DURATION_MS;
  }
  expect(updates.map((u) => [u.stage, u.progress])).toEqual([['accepted', 0], ['sent', 0.5], ['delivered', 1]]);
  expect(updates.at(-1)!.stages.every((s) => s.at)).toBe(true);
  expect(updates[0].route.length).toBeGreaterThan(1);
  expect(updates.at(-1)!.position).toEqual(updates[0].route.at(-1));
  expect((await getOrder(o.id)).status).toBe('delivered');
});

test('card number: spaces and dashes are ignored, Mastercard only in 51–55 and 2221–2720', () => {
  expect(isValidCardNumber('5555-5555-5555-4444')).toBe(true);
  expect(detectBrand('5555-5555-5555-4444')).toBe('mastercard');
  expect(detectBrand('4242 4242 4242 4242')).toBe('visa');
  for (const mc of ['5100', '5599', '2221', '2500', '2720']) expect(detectBrand(`${mc}000000000000`)).toBe('mastercard');
  for (const not of ['5000', '5600', '2220', '2721', '2799']) expect(detectBrand(`${not}000000000000`)).toBeNull();
});

test('saveCardChanges can be retried after a partial failure (already removed card = 404 = ok)', async () => {
  const calls = await withFetch((m, url) => (url.endsWith('/a') ? 404 : 204), () => saveCardChanges(['a', 'b'], 'c'));
  expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['DELETE /api/cards/a', 'DELETE /api/cards/b', 'PUT /api/cards/c/default']);
  await expect(withFetch(() => 500, () => saveCardChanges(['a']))).rejects.toMatchObject({ status: 500 });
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

test('smoothRoute passes through every control point and has no sharp turns', () => {
  const controls: [number, number][] = [[0, 0], [1, 2], [3, 3], [4, 5]];
  const r = smoothRoute(controls, 8);
  expect(r).toHaveLength(3 * 8 + 1);
  controls.forEach((c, i) => expect(r[i * 8]).toEqual(c));
  // Max heading change between neighbouring segments stays small (a polyline through the controls turns ~30–60°).
  const heading = (a: number[], b: number[]) => Math.atan2(b[1] - a[1], b[0] - a[0]);
  for (let i = 1; i < r.length - 1; i++) {
    let d = Math.abs(heading(r[i], r[i + 1]) - heading(r[i - 1], r[i]));
    d = Math.min(d, 2 * Math.PI - d);
    expect(d).toBeLessThan((15 * Math.PI) / 180);
  }
});
