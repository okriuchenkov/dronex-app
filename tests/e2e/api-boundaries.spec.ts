import { expect, test } from '@playwright/test';

// The Origin check lives in FastAPI; this proves Next's /api proxy passes Origin through and keeps the API headers.
test('through Next, a foreign Origin is rejected and API answers are no-store', async ({ request, baseURL }) => {
  const evil = await request.post('/api/auth/logout', { headers: { origin: 'https://evil.example' } });
  expect(evil.status()).toBe(403);
  expect(await evil.json()).toEqual({ message: 'Forbidden origin', field: null });
  expect(evil.headers()['cache-control']).toBe('no-store');
  expect(evil.headers()['x-content-type-options']).toBe('nosniff');

  const own = await request.post('/api/auth/logout', { headers: { origin: new URL(baseURL!).origin } });
  expect(own.status()).toBe(204);
});
