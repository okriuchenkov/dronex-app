'use client';

import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';

import { addCard, ApiError } from '@/api';

import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Button } from '../Button/Button';
import { TextField } from '../TextField/TextField';

import s from './Profile.module.css';

type Field = 'holder' | 'number' | 'exp' | 'cvv';

// Card data rule: the full number and CVV live only in this form's state and go straight to addCard(), which checks them
// and sends only {holder, brand, last4, exp}. CVV is dropped after every submit, the number on success (the sheet
// unmounts). Error texts never echo input.
export const AddCardSheet = () => {
  const router = useRouter();
  const [form, setForm] = useState<Record<Field, string>>({ holder: '', number: '', exp: '', cvv: '' });
  const [error, setError] = useState<{ field?: string; message: string }>();
  const [busy, setBusy] = useState(false);
  const close = () => router.replace('/profile');
  const set = (k: Field) => (v: string) => setForm((f) => ({ ...f, [k]: v }));
  const fieldError = (k: Field) => (error?.field === k ? error.message : undefined);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await addCard(form);
      setForm({ holder: '', number: '', exp: '', cvv: '' });
      close();
    } catch (err) {
      setForm((f) => ({ ...f, cvv: '' }));
      if (!(err instanceof ApiError)) return setError({ message: 'Could not add the card' });
      // the server knows the number only as brand + last4: its errors on them belong to the number field
      setError({ field: err.field === 'brand' || err.field === 'last4' ? 'number' : err.field, message: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <BottomSheet open onClose={close} title="Add card">
      {/* method="post" and no `name` on card inputs: a native (pre-hydration) submit can never put the number or CVV in the URL */}
      <form className={s.form} method="post" onSubmit={submit} noValidate>
        <TextField placeholder="Name" autoComplete="cc-name" value={form.holder} onChange={set('holder')} error={fieldError('holder')} />
        <TextField placeholder="Card number" hint="Test card: 4242 4242 4242 4242" autoComplete="cc-number" inputMode="numeric" value={form.number} onChange={set('number')} error={fieldError('number')} />
        <div className={s.pair}>
          <TextField placeholder="MM/YY" autoComplete="cc-exp" inputMode="numeric" value={form.exp} onChange={set('exp')} error={fieldError('exp')} />
          <TextField placeholder="CVV" autoComplete="cc-csc" inputMode="numeric" value={form.cvv} onChange={set('cvv')} error={fieldError('cvv')} />
        </div>
        {error && !error.field && <p role="alert" className={s.alert}>{error.message}</p>}
        <div className={s.submit}>
          <Button type="submit" loading={busy}>Add card</Button>
        </div>
      </form>
    </BottomSheet>
  );
};
