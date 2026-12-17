'use client';

import { useEffect, useRef, useSyncExternalStore } from 'react';

import { isWaking, subscribeWaking } from '@/api/http';

import s from './WakingUp.module.css';

// «Waking up the server…» over any screen while a request is slow (see api/http.ts); no way to close it.
export function WakingUp() {
  const waking = useSyncExternalStore(subscribeWaking, isWaking, () => false);
  const ref = useRef<HTMLDivElement>(null);

  // The last focused element: a button that starts the request is disabled (loses focus) before this screen shows.
  const last = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const on = (e: FocusEvent) => (last.current = e.target as HTMLElement);
    // Focus that came before hydration (a fast Tab, or a test) fired no focusin we could hear.
    if (document.activeElement !== document.body) last.current = document.activeElement as HTMLElement;
    document.addEventListener('focusin', on);
    return () => document.removeEventListener('focusin', on);
  }, []);

  // Focus and clicks under the card are blocked: everything else in <body> is inert meanwhile.
  useEffect(() => {
    if (!waking) return;
    const others = [...document.body.children].filter((el) => el !== ref.current && !(el as HTMLElement).inert);
    others.forEach((el) => ((el as HTMLElement).inert = true));
    const focused = last.current;
    (document.activeElement as HTMLElement | null)?.blur();
    return () => {
      others.forEach((el) => ((el as HTMLElement).inert = false));
      // The button that had focus may stay disabled for a few frames, until the request's result is rendered:
      // retry for ~0.5 s, and never take focus from what the user or the page has focused since.
      let tries = 30;
      const restore = () => {
        if (!focused?.isConnected || document.activeElement !== document.body) return;
        focused.focus();
        if (document.activeElement !== focused && --tries > 0) requestAnimationFrame(restore);
      };
      requestAnimationFrame(restore);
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
