const MAPBOX = 'https://api.mapbox.com';

// Production script-src is strict (nonce + strict-dynamic). Styles stay 'unsafe-inline': React and Mapbox set inline styles.
export function buildCsp(nonce: string, dev: boolean): string {
  return [
    `default-src 'self'`,
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ''}`,
    `style-src 'self' 'unsafe-inline'`,
    `img-src 'self' data: blob: ${MAPBOX}`,
    `font-src 'self'`,
    `connect-src 'self' ${MAPBOX} https://events.mapbox.com${dev ? ' ws:' : ''}`,
    `worker-src blob:`,
    `child-src blob:`,
    `frame-ancestors 'none'`,
    `base-uri 'none'`,
    `form-action 'self'`,
    `object-src 'none'`,
  ].join('; ');
}
