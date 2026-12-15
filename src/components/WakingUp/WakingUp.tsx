'use client';

import { useEffect, useRef, useSyncExternalStore } from 'react';

import { isWaking, subscribeWaking } from '@/api/http';

import s from './WakingUp.module.css';

// «Waking up the server…» over any screen while a request is slow (see api/http.ts); no way to close it.
export function WakingUp() {
  const waking = useSyncExternalStore(subscribeWaking, isWaking, () => false);
  const ref = useRef<HTMLDivElement>(null);

  // Focus and clicks under the card are blocked: everything else in <body> is inert meanwhile.
  useEffect(() => {
    if (!waking) return;
    const others = [...document.body.children].filter((el) => el !== ref.current && !(el as HTMLElement).inert);
    others.forEach((el) => ((el as HTMLElement).inert = true));
    const focused = document.activeElement as HTMLElement | null;
    focused?.blur();
    return () => {
      others.forEach((el) => ((el as HTMLElement).inert = false));
      if (focused?.isConnected) focused.focus();
    };
  }, [waking]);

  // The live region stays mounted; only its content changes, so every screen reader announces it.
  return (
    <div ref={ref}>
      <div role="status" aria-live="polite">
        {waking && (
          <div className={s.scrim}>
            <div className={s.card}>
              <span className={s.spinner} aria-hidden="true" />
              <h2 className={s.title}>Waking up the server…</h2>
              <p className={s.text}>Our free server sleeps when idle. It can take up to a minute to wake up.</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
