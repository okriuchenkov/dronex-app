import { expect, test } from '@playwright/test';

import {
  addCard, saveCardChanges, listHistory, matchesQuery, payOrder, quote, resetStore, subscribeTracking,
  type Order, type Promo, type TrackingUpdate,
} from '@/api';
import { detectBrand, isValidCardNumber } from '@/api/cards';

test.beforeEach(resetStore);

// fetch stub: answers each call with the next reply (a number = that error status; the last reply repeats),
// records what was sent. Answers without a macrotask, like the fastest possible network.
function stubFetch(...replies: unknown[]) {
  const sent: { url: string; method?: string; body?: string }[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    sent.push({ url, method: init?.method, body: init?.body as string | undefined });
    const r = replies.length > 1 ? replies.shift() : replies[0];
    return typeof r === 'number' ? new Response('{"message":"Down"}', { status: r }) : new Response(JSON.stringify(r), { status: 200 });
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

// subscribeTracking with a manual clock and interval (no real waiting) and the fetch stub.
// Flight of 100 s from t0 along a straight 2-point route.
const t0 = Date.parse('2026-12-15T10:00:00Z');
const at = (s: number) => new Date(t0 + s * 1000).toISOString();
const tracking = (stage: string, reached: number[]) => ({
  orderId: 'o1', route: [[0, 0], [10, 0]], paidAt: at(0), durationS: 100, eta: at(100), stage,
  stages: (['accepted', 'sent', 'arriving', 'delivered'] as const).slice(0, reached.length).map((s, i) => ({ stage: s, at: at(reached[i]) })),
});
const flush = () => new Promise((r) => setTimeout(r, 0));

async function track(startS: number, replies: unknown[], run: (tickAt: (s: number) => Promise<void>) => Promise<void>) {
  const { sent, restore } = stubFetch(...replies);
  const real = { now: Date.now, setInterval, clearInterval };
  let now = t0 + startS * 1000;
  let tick = () => {};
  Date.now = () => now;
  globalThis.setInterval = ((fn: () => void) => ((tick = fn), 0)) as unknown as typeof setInterval;
  globalThis.clearInterval = (() => (tick = () => {})) as typeof clearInterval;
  const updates: TrackingUpdate[] = [];
  try {
    const stop = subscribeTracking('o1', (u) => updates.push(u));
    await flush();
    await run(async (s) => {
      now = t0 + s * 1000;
      tick();
      await flush();
    });
    stop();
  } finally {
    Object.assign(globalThis, { setInterval: real.setInterval, clearInterval: real.clearInterval });
    Date.now = real.now;
    restore();
  }
  return { sent: sent.length, updates };
}

test('tracking: position from the browser clock, stage from the server, asks again when the next stage is due', async () => {
  const { sent, updates } = await track(1, [tracking('accepted', [0]), tracking('sent', [0, 5]), tracking('delivered', [0, 5, 70, 100])], async (tickAt) => {
    await tickAt(50); // 50 %: past "sent" (5 %) → asked again → sent
    await tickAt(60); // "arriving" (70 %) not due yet: no request
    await tickAt(100); // the end → asked again → delivered, timer stops
    await tickAt(101);
  });
  expect(sent).toBe(3);
  expect(updates.map((u) => [u.stage, u.progress])).toEqual([
    ['accepted', 0.01], ['accepted', 0.5], ['sent', 0.5], ['sent', 0.6], ['sent', 1], ['delivered', 1],
  ]);
  expect(updates[1].position).toEqual([5, 0]);
  expect(updates.at(-1)!.position).toEqual([10, 0]);
  expect(updates.at(-1)!.stages.map((s) => s.at)).toEqual([at(0), at(5), at(70), at(100)]);
  expect(updates[0].stages.map((s) => s.at)).toEqual([at(0), undefined, undefined, undefined]);
});

test('tracking: a clock ahead of the server or failing requests never ask more than once a second', async () => {
  // the browser thinks "sent" is due (60 %), the server keeps answering "accepted": one request per tick, no storm
  const ahead = await track(60, [tracking('accepted', [0])], async (tickAt) => {
    for (let s = 61; s <= 70; s++) await tickAt(s);
  });
  expect(ahead.sent).toBeLessThanOrEqual(1 + 10);
  // after the first answer the server fails: one request, then a pause of 3 s
  const failing = await track(60, [tracking('accepted', [0]), 503], async (tickAt) => {
    for (let s = 61; s <= 70; s++) await tickAt(s);
  });
  expect(failing.sent).toBeLessThanOrEqual(1 + Math.ceil(10 / 3));
  expect(failing.updates.length).toBeGreaterThan(10); // the drone is still drawn
});

test('tracking: a failed first request is retried by the timer; not found stops', async () => {
  const retried = await track(0, [503, tracking('accepted', [0])], async (tickAt) => {
    for (let s = 1; s <= 4; s++) await tickAt(s); // 503 at 0 s → quiet until 3 s → asked → drawn
  });
  expect(retried.sent).toBe(2);
  expect(retried.updates.at(-1)).toMatchObject({ stage: 'accepted', progress: 0.04 });

  const missing = await track(10, [404], async (tickAt) => {
    for (let s = 11; s <= 15; s++) await tickAt(s);
  });
  expect(missing).toEqual({ sent: 1, updates: [] });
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
