import type { ReactNode } from 'react';

import { Spinner } from '../Spinner/Spinner';
import s from './Button.module.css';

interface ButtonProps {
  children: ReactNode;
  onClick?: () => void;
  type?: 'button' | 'submit';
  disabled?: boolean;
  loading?: boolean;
  variant?: 'primary' | 'ghost' | 'danger';
  autoFocus?: boolean;
  busyLabel?: string; // the accessible name while loading (the spinner has no text)
}

export const Button = ({ children, onClick, type = 'button', disabled, loading, variant = 'primary', autoFocus, busyLabel }: ButtonProps) => (
  <button
    className={`${s.button} ${s[variant]}`}
    type={type}
    disabled={disabled || loading}
    aria-busy={loading || undefined}
    aria-label={loading ? busyLabel : undefined}
    onClick={onClick}
    autoFocus={autoFocus}
  >
    {loading ? <Spinner /> : children}
  </button>
);
