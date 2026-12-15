import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';

import { ApiError } from './errors';
import { getVersion, subscribe } from './http';

// Fetches on mount, on deps change and after any change (invalidate(): API mutations, mock commit()).
// Keeps the previous data while reloading; `loading` = the latest request has not answered yet.
export function useApi<T>(fetcher: () => Promise<T>, deps: unknown[]) {
  const version = useSyncExternalStore(subscribe, getVersion, getVersion);
  const [tick, setTick] = useState(0);
  // ponytail: deps compared by JSON value (ids, strings, plain objects); functions in deps are ignored.
  const request = JSON.stringify([deps, version, tick]);
  const [res, setRes] = useState<{ request?: string; data?: T; error?: ApiError }>({});

  useEffect(() => {
    let alive = true;
    fetcher().then(
      (data) => alive && setRes({ request, data }),
      (e) => alive && setRes((r) => ({ request, data: r.data, error: e instanceof ApiError ? e : new ApiError(500, 'Something went wrong') })),
    );
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- fetcher is re-created every render; `request` tracks the caller's deps
  }, [request]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = res.request === request;
  return { data: res.data, error: current ? res.error : undefined, loading: !current, reload };
}
