'use client';

import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';

import { ApiError, deleteAccount, getMe, updateMe, useApi, type User } from '@/api';

import { PasswordField } from '../AuthScreen/AuthScreen';
import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { TextField } from '../TextField/TextField';
import { ConfirmDialog } from '../ConfirmDialog/ConfirmDialog';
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
  const [asking, setAsking] = useState(false);
  const [delPassword, setDelPassword] = useState('');
  const [delError, setDelError] = useState<{ field?: string; message: string }>();
  const [deleting, setDeleting] = useState(false);
  // "Try demo" accounts have no password and go by themselves after a day: no delete action (the server refuses too)
  const isDemo = me.email.endsWith('@demo.dronex.invalid');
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

  const closeDelete = () => { setAsking(false); setDelPassword(''); setDelError(undefined); }; // the password never outlives the dialog

  const remove = async () => {
    setDeleting(true);
    setDelError(undefined);
    try {
      await deleteAccount(delPassword);
      router.replace('/sign'); // the cookie is cleared by the server; replace keeps Back from showing the profile
    } catch (err) {
      setDelError(err instanceof ApiError ? { field: err.field, message: err.message } : { message: 'Could not delete the account' });
      setDeleting(false);
    }
  };

  return (
    <>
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
        {!isDemo && <button type="button" className={s.quiet} onClick={() => setAsking(true)}>Delete account</button>}
      </div>
    </form>
    <ConfirmDialog
      open={asking}
      title="Delete your account?"
      text="This permanently deletes:"
      confirm="Delete account"
      keep="Keep account"
      busy={deleting}
      confirmDisabled={!delPassword}
      onConfirm={remove}
      onClose={closeDelete}
    >
      <ul className={s.dlgList}>
        <li>Your profile and saved cards</li>
        <li>All orders, receipts and flight history</li>
        <li>Notifications and assistant chats</li>
      </ul>
      <p className={s.dlgNote}>This can’t be undone.</p>
      {delError && delError.field !== 'currentPassword' && <p role="alert" className={s.refuse}>{delError.message}</p>}
      <fieldset className={s.dlgField} disabled={deleting}>
        <PasswordField placeholder="Enter your password" autoComplete="current-password" value={delPassword} onChange={setDelPassword} error={delError?.field === 'currentPassword' ? delError.message : undefined} />
      </fieldset>
    </ConfirmDialog>
    </>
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
