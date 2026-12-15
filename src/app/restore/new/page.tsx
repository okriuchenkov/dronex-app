'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';

import { ApiError, confirmPasswordReset } from '@/api';
import { AuthScreen, PasswordField, useSubmit } from '@/components/AuthScreen/AuthScreen';
import s from '@/components/AuthScreen/AuthScreen.module.css';
import { Button } from '@/components/Button/Button';

const footer = { text: 'Remembered the password', label: 'Return', href: '/sign' };
const title = <>New <br />password</>;

export default function NewPassword() {
  const router = useRouter();
  // undefined until read from the URL; '' = no token.
  const [token, setToken] = useState<string>();
  const [password, setPassword] = useState('');
  const [expired, setExpired] = useState(false);
  const read = useRef(false); // Strict Mode runs the effect twice: the second time the URL is already clean
  useEffect(() => {
    if (read.current) return;
    read.current = true;
    // #token= (the fragment never reaches the server or Referer); ?token= — letters sent before M3.
    setToken(new URLSearchParams(location.hash.slice(1)).get('token') ?? new URLSearchParams(location.search).get('token') ?? '');
    history.replaceState(null, '', location.pathname); // both leave the address bar (history, shoulder surfing)
  }, []);
  const { errors, loading, submit } = useSubmit(async () => {
    try {
      await confirmPasswordReset(token!, password);
    } catch (e) {
      if (e instanceof ApiError && !e.field && e.status === 400) return setExpired(true);
      throw e;
    }
    router.replace('/home');
  });

  if (token === undefined) return null;
  if (!token || expired) {
    return (
      <AuthScreen title={title} onSubmit={(e) => e.preventDefault()} footer={footer}>
        <div role="status">
          <p className={s.status}>This link is invalid or expired</p>
          <p className={s.note}>Password recovery links work once and for 30 minutes.</p>
        </div>
        <Link href="/restore" className={`${s.link} ${s.again}`}>Request a new link</Link>
      </AuthScreen>
    );
  }
  return (
    <AuthScreen title={title} onSubmit={submit} error={errors.form} footer={footer}>
      <PasswordField placeholder="New password" autoComplete="new-password" value={password} onChange={setPassword} error={errors.password} />
      <Button type="submit" disabled={!password} loading={loading}>Save</Button>
    </AuthScreen>
  );
}
