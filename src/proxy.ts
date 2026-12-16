import { NextResponse, type NextRequest } from 'next/server';

import { buildCsp } from '@/lib/csp';

const dev = process.env.NODE_ENV === 'development';

// Server-only (no NEXT_PUBLIC_): read at request time, never in the client bundle.
const apiUrl = process.env.API_URL || 'http://localhost:8000';

// /api/* → FastAPI, with the visitor's IP and the shared secret; the browser's own headers of these names are overwritten
// or dropped. IP: on Vercel its x-real-ip (Vercel sets it itself and overwrites the client's; Next 16 has no request.ip),
// elsewhere (next dev/start) a client could forge that header, so all local visitors are 127.0.0.1.
function toApi(request: NextRequest) {
  const headers = new Headers(request.headers);
  headers.set('x-client-ip', (process.env.VERCEL && request.headers.get('x-real-ip')) || '127.0.0.1');
  if (process.env.PROXY_SECRET) headers.set('x-proxy-secret', process.env.PROXY_SECRET);
  else headers.delete('x-proxy-secret');
  return NextResponse.rewrite(new URL(request.nextUrl.pathname + request.nextUrl.search, apiUrl), { request: { headers } });
}

export function proxy(request: NextRequest) {
  if (request.nextUrl.pathname === '/api' || request.nextUrl.pathname.startsWith('/api/')) return toApi(request);
  const nonce = btoa(crypto.randomUUID());
  const csp = buildCsp(nonce, dev, apiUrl);
  const headers = new Headers(request.headers);
  headers.set('x-nonce', nonce);
  headers.set('Content-Security-Policy', csp);
  const res = NextResponse.next({ request: { headers } });
  res.headers.set('Content-Security-Policy', csp);
  res.headers.set('X-Content-Type-Options', 'nosniff');
  // The reset token is in /restore/new's URL: it must not leak in Referer.
  res.headers.set('Referrer-Policy', request.nextUrl.pathname === '/restore/new' ? 'no-referrer' : 'strict-origin-when-cross-origin');
  res.headers.set('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()');
  if (!dev) res.headers.set('Strict-Transport-Security', 'max-age=63072000; includeSubDomains');
  return res;
}

export const config = {
  matcher: ['/api/:path*', {
    source: '/((?!api|_next/static|_next/image|fonts|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|ico|webp|otf|woff2?)$).*)',
    missing: [{ type: 'header', key: 'next-router-prefetch' }, { type: 'header', key: 'purpose', value: 'prefetch' }],
  }],
};
