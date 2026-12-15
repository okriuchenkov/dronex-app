import { expect, test } from '@playwright/test';

test('page headers', async ({ request }) => {
  const h = (await request.get('/sign')).headers();
  expect(h['content-security-policy']).toMatch(/script-src [^;]*'nonce-[A-Za-z0-9+/=]+'/);
  expect(h['x-content-type-options']).toBe('nosniff');
  expect(h['referrer-policy']).toBe('strict-origin-when-cross-origin');
  expect(h['permissions-policy']).toContain('camera=()');
  expect((await request.get('/restore/new')).headers()['referrer-policy']).toBe('no-referrer');
});

test('nonce differs per request and is on the theme script', async ({ request }) => {
  const nonce = async () => {
    const r = await request.get('/sign');
    const n = /'nonce-([^']+)'/.exec(r.headers()['content-security-policy'])![1];
    expect(await r.text()).toContain(`nonce="${n}"`);
    return n;
  };
  expect(await nonce()).not.toBe(await nonce());
});
