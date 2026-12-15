'use client';

import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';

import { ApiError, getMe, updateMe, useApi, type User } from '@/api';

import { PasswordField } from '../AuthScreen/AuthScreen';
import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { TextField } from '../TextField/TextField';
import { LoadError } from '../LoadError/LoadError';

import s from './Profile.module.css';

const Form = ({ me }: { me: User }) => {
  const router = useRouter();
  const [name, setName] = useState(me.name);
  const [email, setEmail] = useState(me.email);
  const [currentPassword, setCurrentPassword] = useState('');
  const [error, setError] = useState<{ field?: string; message: string }>();
  const [busy, setBusy] = useState(false);
  // a new e-mail (trim + lower case, as the server compares) needs the current password
  const emailChanged = email.trim().toLowerCase() !== me.email.toLowerCase();
  const fieldError = (k: string) => (error?.field === k ? error.message : undefined);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await updateMe({ name, email, ...(emailChanged && { currentPassword }) });
      router.push('/profile');
    } catch (err) {
      setError(err instanceof ApiError ? { field: err.field, message: err.message } : { message: 'Could not save changes' });
      setBusy(false);
    }
  };

  return (
    <form className={s.screen} onSubmit={submit} noValidate>
      <h2 className={s.h2}>Personal information</h2>
      {/* visible captions as in 31-edit-profile; the inputs get their names from aria-label */}
      <div className={s.labelled}>
        <span aria-hidden="true">Name</span>
        <TextField placeholder="Name" name="name" autoComplete="name" value={name} onChange={setName} error={fieldError('name')} />
      </div>
      <div className={s.labelled}>
        <span aria-hidden="true">E-mail</span>
        <TextField placeholder="E-mail" name="email" type="email" inputMode="email" autoComplete="email" value={email} onChange={setEmail} error={fieldError('email')} />
      </div>
      {emailChanged && (
        <div className={s.labelled}>
          <span aria-hidden="true">Current password</span>
          <PasswordField placeholder="Current password" autoComplete="current-password" value={currentPassword} onChange={setCurrentPassword} error={fieldError('currentPassword')} />
        </div>
      )}
      {error && !['name', 'email', 'currentPassword'].includes(error.field ?? '') && <p role="alert" className={s.alert}>{error.message}</p>}
      <div className={s.submit}>
        <Button type="submit" loading={busy} disabled={emailChanged && !currentPassword}>Save changes</Button>
      </div>
    </form>
  );
};

export const EditProfilePage = () => {
  const { data: me, error, reload } = useApi(getMe, []);
  return (
    <div className={s.page}>
      <AppHeader title="Edit Profile" />
      <main className={s.body}>{me ? <Form me={me} /> : error && <LoadError what="profile" onRetry={reload} />}</main>
    </div>
  );
};
