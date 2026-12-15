'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState, useSyncExternalStore } from 'react';

import { getSession } from '@/api';
import { getVersion, subscribe } from '@/api/http';

// Client-side guard; the session is the server's HttpOnly cookie, asked at /api/auth/session.
// Default: private screen, no session → /sign. `guest`: sign-in / register screens, session present → /home.
// Re-asked on every screen change and after every change (login, logout…); any 401 ('dronex:signed-out') → no session.
export function RequireSession({ children, guest = false }: { children: React.ReactNode; guest?: boolean }) {
  const router = useRouter();
  const path = usePathname();
  const version = useSyncExternalStore(subscribe, getVersion, getVersion);
  // undefined until the server answers: session unknown yet.
  const [email, setEmail] = useState<string | null>();
  const hidden = guest ? !!email : !email;

  useEffect(() => {
    let alive = true;
    // Server unreachable counts as signed out: /sign instead of a blank screen.
    getSession().then((s) => alive && setEmail(s?.email ?? null), () => alive && setEmail(null));
    return () => {
      alive = false;
    };
  }, [path, version]);

  useEffect(() => {
    const out = () => setEmail(null);
    window.addEventListener('dronex:signed-out', out);
    return () => window.removeEventListener('dronex:signed-out', out);
  }, []);

  useEffect(() => {
    if (email !== undefined && hidden) router.replace(guest ? '/home' : '/sign');
  }, [email, hidden, guest, router]);

  return hidden ? null : children;
}
