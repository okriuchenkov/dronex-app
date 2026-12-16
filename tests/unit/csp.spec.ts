import { expect, test } from '@playwright/test';

import { buildCsp } from '@/lib/csp';

const directive = (csp: string, name: string) => csp.split('; ').find((d) => d.startsWith(`${name} `)) ?? '';

test('production script-src is strict', () => {
  const s = directive(buildCsp('abc', false), 'script-src');
  expect(s).toContain(`'nonce-abc'`);
  expect(s).toContain(`'strict-dynamic'`);
  expect(s).not.toContain('unsafe-inline');
  expect(s).not.toContain('unsafe-eval');
});

test('dev allows hot reload only in dev', () => {
  expect(buildCsp('abc', true)).toContain(`'unsafe-eval'`);
  expect(buildCsp('abc', false)).not.toContain(`'unsafe-eval'`);
  expect(buildCsp('abc', false)).not.toContain('ws:');
});

test('connect-src gets the WebSocket origin of the API, never a bare scheme in production', () => {
  const connect = (api: string) => directive(buildCsp('abc', false, api), 'connect-src');
  expect(connect('https://api.example.com')).toContain(' wss://api.example.com');
  expect(connect('https://api.example.com')).not.toMatch(/ wss?:( |$)/);
  expect(connect('http://localhost:8000')).toContain(' ws://localhost:8000');
});

test('mapbox and framing', () => {
  const csp = buildCsp('abc', false);
  expect(directive(csp, 'connect-src')).toContain('https://api.mapbox.com');
  expect(directive(csp, 'connect-src')).toContain('https://events.mapbox.com');
  for (const d of ['worker-src blob:', `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'none'`]) expect(csp).toContain(d);
});
