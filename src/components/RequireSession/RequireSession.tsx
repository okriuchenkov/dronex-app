'use client';

import { useRouter } from 'next/navigation';
import { useEffect, useSyncExternalStore } from 'react';

import { getSession } from '@/api';
import { subscribe } from '@/api/store';

// Client-side guard (the mock session lives in localStorage). Default: private screen, no session → /sign.
// `guest`: sign-in / register screens, session present → /home.
export function RequireSession({ children, guest = false }: { children: React.ReactNode; guest?: boolean }) {
  const router = useRouter();
  // undefined on the server / first hydration pass: session unknown yet.
  const email = useSyncExternalStore(subscribe, () => getSession()?.email ?? null, () => undefined);
  const hidden = guest ? !!email : !email;

  useEffect(() => {
    if (email !== undefined && hidden) router.replace(guest ? '/home' : '/sign');
  }, [email, hidden, guest, router]);

  return hidden ? null : children;
}
