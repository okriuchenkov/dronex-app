'use client';

import { useState } from 'react';

import { requestPasswordReset } from '@/api';
import { AuthScreen, useSubmit } from '@/components/AuthScreen/AuthScreen';
import s from '@/components/AuthScreen/AuthScreen.module.css';
import { Button } from '@/components/Button/Button';
import { TextField } from '@/components/TextField/TextField';

export default function Restore() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const { errors, loading, submit } = useSubmit(async () => {
    await requestPasswordReset(email);
    setSent(true);
  });
  return (
    <AuthScreen
      title={<>Restore <br />the password</>}
      intro={sent ? undefined : 'Enter the e-mail provided upon registration - we will send you password recovery link'}
      onSubmit={submit}
      error={errors.form}
      footer={{ text: 'Remembered the password', label: 'Return', href: '/sign' }}
    >
      {sent ? (
        <div role="status">
          <p className={s.status}>Check your e-mail</p>
          <p className={s.note}>We sent a password recovery link to {email.trim()}</p>
        </div>
      ) : (
        <>
          <TextField value={email} onChange={setEmail} placeholder="E-mail" type="email" inputMode="email" name="email" autoComplete="email" error={errors.email} />
          <Button type="submit" disabled={!email} loading={loading}>Send</Button>
        </>
      )}
    </AuthScreen>
  );
}
