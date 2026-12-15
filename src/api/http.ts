import { ApiError } from './errors';

// Cache version: bumped after every successful change (and by the mocks' commit()), useApi refetches on it.
let version = 0;
const listeners = new Set<() => void>();

export function invalidate(): void {
  version++;
  listeners.forEach((l) => l());
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const getVersion = () => version;

// Same-origin JSON call to the backend (Next rewrites /api/* to it); the session is the HttpOnly cookie.
// Non-2xx → ApiError(status, message, field); 401 → 'dronex:signed-out' (RequireSession leads to /sign).
export async function api<T>(method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown, readOnly = false): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    ...(body !== undefined && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  });
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event('dronex:signed-out'));
    const e = await res.json().catch(() => ({}));
    throw new ApiError(res.status, e.message || 'Something went wrong, try again', e.field ?? undefined);
  }
  if (method !== 'GET' && !readOnly) invalidate(); // readOnly: a POST that changes nothing (quote), else useApi would refetch it forever
  return (res.status === 204 || res.status === 202 ? undefined : await res.json()) as T;
}
