'use client';

import Link from 'next/link';
import { useState, type FormEvent, type ReactNode } from 'react';

import { ApiError } from '@/api';

import { Icon } from '../Icon/Icon';
import { TextField } from '../TextField/TextField';
import s from './AuthScreen.module.css';

type Errors = Record<string, string>;

// Shared layout of screens 02–04: title, form, footer link pinned to the bottom.
export function AuthScreen({ title, intro, onSubmit, error, footer, children }: {
  title: ReactNode;
  intro?: ReactNode;
  onSubmit: (e: FormEvent) => void;
  error?: string;
  footer: { text: string; label: string; href: string };
  children: ReactNode;
}) {
  return (
    <main className={s.screen}>
      <h1 className={s.title}>{title}</h1>
      {intro && <p className={s.intro}>{intro}</p>}
      <form className={s.form} onSubmit={onSubmit} noValidate>
        {children}
        {error && <p role="alert" className={s.error}>{error}</p>}
      </form>
      <FooterLink {...footer} />
    </main>
  );
}

export function FooterLink({ text, label, href }: { text: string; label: string; href: string }) {
  return (
    <p className={s.footer}>
      {text} <Link href={href} className={s.link}>{label}</Link>
    </p>
  );
}

export function Policy() {
  return (
    <p className={s.policy}>
      By continuing, I agree to <span className={s.underline}>Privacy Policy and Terms of Use</span>
    </p>
  );
}

// Visual only in M1: no OAuth yet.
export function Social({ title }: { title: string }) {
  return (
    <div className={s.social}>
      <p className={s.socialTitle}>{title}</p>
      <div className={s.socialRow}>
        {['Facebook', 'Google'].map((name) => (
          <button key={name} type="button" className={s.socialButton} aria-disabled="true">
            <Icon src={`/${name.toLowerCase()}.svg`} size={24} />
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}

export function PasswordField({ value, onChange, error, autoComplete, placeholder = 'Password' }: {
  value: string;
  onChange: (v: string) => void;
  error?: string;
  autoComplete: 'current-password' | 'new-password';
  placeholder?: string;
}) {
  const [shown, setShown] = useState(false);
  return (
    <TextField
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      type={shown ? 'text' : 'password'}
      name="password"
      autoComplete={autoComplete}
      error={error}
      trailing={
        <button type="button" className={s.eye} onClick={() => setShown(!shown)} aria-label={shown ? 'Hide password' : 'Show password'}>
          <Icon src={shown ? '/icons/eye.svg' : '/icons/eye-closed.svg'} size={24} />
        </button>
      }
    />
  );
}

// Runs an API call; ApiError.field goes under that field, anything else under the form. Never rejects.
export function useSubmit(action: () => Promise<unknown>) {
  const [errors, setErrors] = useState<Errors>({});
  const [loading, setLoading] = useState(false);
  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    setErrors({});
    setLoading(true);
    try {
      await action();
    } catch (err) {
      const field = err instanceof ApiError && err.field ? err.field : 'form';
      setErrors({ [field]: err instanceof ApiError ? err.message : 'Something went wrong, try again' });
    } finally {
      setLoading(false);
    }
  };
  return { errors, loading, submit };
}
