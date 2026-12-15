import { NextResponse, type NextRequest } from 'next/server';

import { buildCsp } from '@/lib/csp';

const dev = process.env.NODE_ENV === 'development';

export function proxy(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const csp = buildCsp(nonce, dev);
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
  matcher: [{
    source: '/((?!api|_next/static|_next/image|fonts|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|ico|webp|otf|woff2?)$).*)',
    missing: [{ type: 'header', key: 'next-router-prefetch' }, { type: 'header', key: 'purpose', value: 'prefetch' }],
  }],
};
