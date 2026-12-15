'use client';

import Link from 'next/link';
import { useState } from 'react';

import { DEMO_TIMEOUT, login, startDemo } from '@/api';
import { AuthScreen, PasswordField, Policy, Social, useSubmit } from '@/components/AuthScreen/AuthScreen';
import s from '@/components/AuthScreen/AuthScreen.module.css';
import { Button } from '@/components/Button/Button';
import { LoadError } from '@/components/LoadError/LoadError';
import { RequireSession } from '@/components/RequireSession/RequireSession';
import { TextField } from '@/components/TextField/TextField';

export default function Sign() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  // On success the guest guard replaces the route with /home.
  const { errors, loading, submit } = useSubmit(() => login(email, password));
  const demo = useSubmit(startDemo);
  const demoDown = demo.errors.form === DEMO_TIMEOUT;
  return (
    <RequireSession guest>
      <AuthScreen title="Sign In" onSubmit={submit} error={errors.form} footer={{ text: 'Have no account?', label: 'Sign up', href: '/register' }}>
        <TextField value={email} onChange={setEmail} placeholder="E-mail" type="email" inputMode="email" name="email" autoComplete="email" error={errors.email} />
        <PasswordField value={password} onChange={setPassword} autoComplete="current-password" error={errors.password} />
        <Link href="/restore" className={s.aside}>Forgot password?</Link>
        <Button type="submit" disabled={!email || !password || demo.loading} loading={loading}>Next</Button>
        <Button variant="ghost" disabled={loading} loading={demo.loading} onClick={() => demo.submit()}>Try demo</Button>
        <p className={s.hint}>No sign-up needed: we create a demo account for you.</p>
        {demo.errors.form && !demoDown && <p role="alert" className={s.error}>{demo.errors.form}</p>}
        {demoDown && <LoadError message={DEMO_TIMEOUT} onRetry={() => demo.submit()} />}
        <Policy />
        <Social title="Or Log in using" />
      </AuthScreen>
    </RequireSession>
  );
}
