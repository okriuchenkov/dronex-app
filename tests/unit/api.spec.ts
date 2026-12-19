import { expect, test } from '@playwright/test';

import {
  addCard, saveCardChanges, matchesQuery, payOrder, quote, subscribeTracking,
  type Order, type Promo, type TrackingUpdate,
} from '@/api';
import { detectBrand, isValidCardNumber } from '@/api/cards';

// fetch stub: answers each call with the next reply (a number = that error status; the last reply repeats),
// records what was sent. Answers without a macrotask, like the fastest possible network.
function stubFetch(...replies: unknown[]) {
  const sent: { url: string; method?: string; body?: string }[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    if (url.endsWith('/realtime/ticket')) return new Response('{"message":"Down"}', { status: 503 }); // no WebSocket here: tracking polls
    sent.push({ url, method: init?.method, body: init?.body as string | undefined });
    const r = replies.length > 1 ? replies.shift() : replies[0];
    return typeof r === 'number' ? new Response('{"message":"Down"}', { status: r }) : new Response(JSON.stringify(r), { status: 200 });
  }) as typeof fetch;
  return { sent, restore: () => void (globalThis.fetch = real) };
}

test('payOrder checks the CVV here and sends only method card, cardId (+ promoId when chosen)', async () => {
  const { sent, restore } = stubFetch({ id: 'o1', status: 'in_progress' }, { id: 'o2', status: 'in_progress' });
  try {
    await expect(payOrder('o1', { cardId: 'c1', cvv: '12', version: 1 })).rejects.toMatchObject({ field: 'cvv' });
    await payOrder('o1', { cardId: 'c1', cvv: '123', version: 1 });
    await payOrder('o2', { cardId: 'c1', cvv: '1234', promoId: 'p1', version: 2 });
  } finally {
    restore();
  }
  expect(sent).toEqual([
    { url: '/api/orders/o1/pay', method: 'POST', body: '{"method":"card","cardId":"c1","version":1}' },
    { url: '/api/orders/o2/pay', method: 'POST', body: '{"method":"card","cardId":"c1","version":2,"promoId":"p1"}' },
  ]);
});

test('quote applies promo to amount only', () => {
  const o = { amount: 22, taxes: 2.84 } as Order;
  expect(quote(o)).toEqual({ goods: 0, amount: 22, discount: 0, taxes: 2.84, total: 24.84 }); // no goods: as before M6b
  expect(quote(o, { discountPercent: 20 } as Promo).total).toBe(20.44);
  // 5 % of $11.30 is exactly half a cent: the server rounds it up ($0.57), so does the sheet
  expect(quote({ amount: 11.3, taxes: 1 } as Order, { discountPercent: 5 } as Promo)).toEqual({ goods: 0, amount: 11.3, discount: 0.57, taxes: 1, total: 11.73 });
  // goods are charged in full (M6b): the promo discounts delivery only
  expect(quote({ goods: 18, amount: 22, taxes: 2.84 } as Order, { discountPercent: 20 } as Promo)).toEqual({ goods: 18, amount: 22, discount: 4.4, taxes: 2.84, total: 38.44 });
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

// subscribeTracking with a manual interval (no real waiting) and the fetch stub. Everything shown comes from the server.
const t0 = Date.parse('2026-12-15T10:00:00Z');
const at = (s: number) => new Date(t0 + s * 1000).toISOString();
const tracking = (stage: string, reached: number[], progress = 0, events: unknown[] = []) => ({
  orderId: 'o1', route: [[0, 0], [10, 0]], position: [10 * progress, 0], progress, stage, eta: at(130), departsAt: at(30),
  status: stage === 'delivered' ? 'delivered' : 'in_progress', events,
  stages: (['accepted', 'sent', 'arriving', 'delivered'] as const).slice(0, reached.length).map((s, i) => ({ stage: s, at: at(reached[i]) })),
});
const flush = () => new Promise((r) => setTimeout(r, 0));

async function track(replies: unknown[], run: (tick: () => Promise<void>) => Promise<void>) {
  const { sent, restore } = stubFetch(...replies);
  const real = { setInterval, clearInterval };
  let every = 0;
  let tick = () => {};
  globalThis.setInterval = ((fn: () => void, ms: number) => ((tick = fn), (every = ms), 0)) as unknown as typeof setInterval;
  globalThis.clearInterval = (() => (tick = () => {})) as typeof clearInterval;
  const updates: TrackingUpdate[] = [];
  try {
    const stop = subscribeTracking('o1', (u) => updates.push(u));
    await flush();
    await run(async () => {
      tick();
      await flush();
    });
    stop();
  } finally {
    Object.assign(globalThis, { setInterval: real.setInterval, clearInterval: real.clearInterval });
    restore();
  }
  return { sent: sent.length, every, updates };
}

test('tracking: position, stage, ETA and events from the server every 2 s; stops at Delivered', async () => {
  const wind = { at: at(60), kind: 'wind', delayS: 90 };
  const { sent, every, updates } = await track(
    [tracking('accepted', [0]), tracking('sent', [0, 30], 0.5, [wind]), tracking('delivered', [0, 30, 100, 130], 1, [wind])],
    async (tick) => {
      for (let i = 0; i < 4; i++) await tick(); // the last two: after Delivered, nothing more is asked
    },
  );
  expect(every).toBe(2000);
  expect(sent).toBe(3);
  expect(updates.map((u) => [u.stage, u.progress, u.position])).toEqual([
    ['accepted', 0, [0, 0]], ['sent', 0.5, [5, 0]], ['delivered', 1, [10, 0]],
  ]);
  expect(updates[1].events).toEqual([wind]);
  expect(updates[0].stages.map((s) => s.at)).toEqual([at(0), undefined, undefined, undefined]);
  expect(updates.at(-1)!.stages.map((s) => s.at)).toEqual([at(0), at(30), at(100), at(130)]);
});

test('tracking: a failed request is retried by the next poll; not found or not paid stops', async () => {
  const retried = await track([500, tracking('accepted', [0])], async (tick) => {
    await tick();
    await tick();
  });
  expect(retried.sent).toBe(3);
  expect(retried.updates).toHaveLength(2);

  for (const status of [404, 409]) {
    const missing = await track([status], async (tick) => {
      for (let i = 0; i < 3; i++) await tick();
    });
    expect(missing).toMatchObject({ sent: 1, updates: [] });
  }
});

test('tracking: after the order is cancelled (409) the poll stops, even if it was seen before', async () => {
  const { sent, updates } = await track([tracking('accepted', [0]), 409], async (tick) => {
    for (let i = 0; i < 4; i++) await tick();
  });
  expect([sent, updates.length]).toEqual([2, 1]);
});

test('tracking: a slow answer is never asked again while it is on the way', async () => {
  const { sent, restore } = stubFetch(tracking('accepted', [0]));
  const real = { setInterval, clearInterval, fetch: globalThis.fetch };
  let tick = () => {};
  let answer = () => {};
  const stubbed = globalThis.fetch;
  globalThis.fetch = ((...a: Parameters<typeof fetch>) => new Promise((r) => (answer = () => r(stubbed(...a))))) as typeof fetch;
  globalThis.setInterval = ((fn: () => void) => ((tick = fn), 0)) as unknown as typeof setInterval;
  globalThis.clearInterval = (() => (tick = () => {})) as typeof clearInterval;
  const updates: TrackingUpdate[] = [];
  try {
    const stop = subscribeTracking('o1', (u) => updates.push(u));
    tick();
    tick();
    answer();
    await flush();
    await flush();
    stop();
  } finally {
    Object.assign(globalThis, real);
    restore();
  }
  expect(sent).toHaveLength(1);
  expect(updates).toHaveLength(1);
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
