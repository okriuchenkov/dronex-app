import { expect, test } from '@playwright/test';

// The Origin check lives in FastAPI; this proves Next's /api proxy passes Origin through and keeps the API headers.
test('through Next, a foreign Origin is rejected and API answers are no-store', async ({ request, baseURL }) => {
  const evil = await request.post('/api/auth/logout', { headers: { origin: 'https://evil.example' } });
  expect(evil.status()).toBe(403);
  expect(await evil.json()).toEqual({ message: 'Forbidden origin', field: null, code: null });
  expect(evil.headers()['cache-control']).toBe('no-store');
  expect(evil.headers()['x-content-type-options']).toBe('nosniff');

  const own = await request.post('/api/auth/logout', { headers: { origin: new URL(baseURL!).origin } });
  expect(own.status()).toBe(204);
});

// The proxy overwrites both headers: a wrong secret from the browser does not get a 403, a forged IP is not counted.
test('X-Client-IP and X-Proxy-Secret from the browser never reach the API', async ({ request }) => {
  const email = `e2e-${crypto.randomUUID()}@example.com`;
  const wrong = (ip: string) => request.post('/api/auth/login', {
    data: { email, password: 'wrong-password' },
    headers: { 'x-client-ip': ip, 'x-proxy-secret': 'wrong' },
  });
  for (let i = 0; i < 5; i++) expect((await wrong(`6.6.6.${6 + i}`)).status()).toBe(401);
  // 5 wrong per e-mail and IP: had the forged addresses reached the API, a new one would get its own counter.
  expect((await wrong('7.7.7.7')).status()).toBe(429);
});

test('the API itself refuses a request without the proxy secret', async ({ request }) => {
  const r = await request.get(`${process.env.PW_API_URL}/api/auth/session`);
  expect(r.status()).toBe(403);
  expect(await r.json()).toEqual({ message: 'Forbidden', field: null, code: null });
});
