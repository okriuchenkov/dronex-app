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

const WAKE_AFTER = 3_000; // a request this slow: the free server is probably asleep → «Waking up…»
export const GIVE_UP = 90_000; // after this the screen goes away and the caller shows its error
const RETRY_STATUS = [502, 503, 504];

// Number of requests that are "slow" now; WakingUp subscribes. Requests are never aborted or repeated by a timer.
let slow = 0;
const wakeListeners = new Set<() => void>();
const setSlow = (d: number) => {
  slow += d;
  wakeListeners.forEach((l) => l());
};
export const subscribeWaking = (l: () => void) => {
  wakeListeners.add(l);
  return () => wakeListeners.delete(l);
};
export const isWaking = () => slow > 0;

function trackSlow(): () => void {
  let on = false;
  const end = () => {
    clearTimeout(t1);
    clearTimeout(t2);
    if (on) setSlow(-1);
    on = false;
  };
  const t1 = setTimeout(() => {
    on = true;
    setSlow(1);
  }, WAKE_AFTER);
  const t2 = setTimeout(end, GIVE_UP);
  return end;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// Same-origin JSON call to the backend (Next rewrites /api/* to it); the session is the HttpOnly cookie.
// Non-2xx → ApiError(status, message, field); 401 → 'dronex:signed-out' (RequireSession leads to /sign).
// Only GET is repeated (502/503/504, up to GIVE_UP in total): a repeated POST could create a second account or payment.
export async function api<T>(method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown, readOnly = false, headers?: Record<string, string>): Promise<T> {
  const end = trackSlow();
  const deadline = Date.now() + GIVE_UP;
  // A GET that hangs (retries included) is aborted at GIVE_UP: the screen gets an error instead of an endless spinner.
  // Other methods are never aborted: the server may still have done the work.
  const ctrl = new AbortController();
  const abortTimer = method === 'GET' ? setTimeout(() => ctrl.abort(), GIVE_UP) : undefined;
  try {
    let res: Response;
    for (let attempt = 1; ; attempt++) {
      res = await fetch(`/api${path}`, {
        method,
        signal: ctrl.signal,
        credentials: 'same-origin',
        ...(body !== undefined && { headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) }),
      });
      if (method !== 'GET' || !RETRY_STATUS.includes(res.status) || Date.now() >= deadline) break;
      await sleep(Math.min(500 * attempt, 5000));
    }
    if (!res.ok) {
      if (res.status === 401) window.dispatchEvent(new Event('dronex:signed-out'));
      const { message, field, code, ...body } = await res.json().catch(() => ({}));
      throw new ApiError(res.status, message || 'Something went wrong, try again', field ?? undefined, code ?? undefined, body);
    }
    if (method !== 'GET' && !readOnly) invalidate(); // readOnly: a POST that changes nothing (quote), else useApi would refetch it forever
    return (res.status === 204 || res.status === 202 ? undefined : await res.json()) as T;
  } catch (e) {
    if (ctrl.signal.aborted) throw new ApiError(504, 'The server is not responding');
    throw e;
  } finally {
    clearTimeout(abortTimer);
    end();
  }
}
