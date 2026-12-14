'use client';

import { useState } from 'react';

import { register } from '@/api';
import { AuthScreen, PasswordField, Policy, Social, useSubmit } from '@/components/AuthScreen/AuthScreen';
import { Button } from '@/components/Button/Button';
import { RequireSession } from '@/components/RequireSession/RequireSession';
import { TextField } from '@/components/TextField/TextField';

export default function Register() {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  // On success the guest guard replaces the route with /home.
  const { errors, loading, submit } = useSubmit(() => register(name, email, password));
  return (
    <RequireSession guest>
      <AuthScreen title="Create account" onSubmit={submit} error={errors.form} footer={{ text: 'Already have an account?', label: 'Log in', href: '/sign' }}>
        <TextField value={name} onChange={setName} placeholder="Name" name="name" autoComplete="name" error={errors.name} />
        <TextField value={email} onChange={setEmail} placeholder="E-mail" type="email" inputMode="email" name="email" autoComplete="email" error={errors.email} />
        <PasswordField value={password} onChange={setPassword} autoComplete="new-password" error={errors.password} />
        <Button type="submit" disabled={!name || !email || !password} loading={loading}>Next</Button>
        <Policy />
        <Social title="Or Sign up using" />
      </AuthScreen>
    </RequireSession>
  );
}
