'use client';

import { useEffect, useId, useRef } from 'react';

import { Button } from '../Button/Button';

import s from './ConfirmDialog.module.css';

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  text: string;
  confirm: string;
  keep: string;
  busy?: boolean;
  error?: string;
  onConfirm: () => void;
  onClose: () => void;
}

// Native <dialog> as in BottomSheet (focus trap, Esc, focus back). Focus starts on the safe action.
export const ConfirmDialog = ({ open, title, text, confirm, keep, busy, error, onConfirm, onClose }: ConfirmDialogProps) => {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      d.querySelector<HTMLElement>('button:last-of-type')?.focus(); // the safe action (autofocus fires before the dialog is open)
    }
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog ref={ref} className={s.dialog} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); if (!busy) onClose(); }}>
      {open && (
        <div className={s.card}>
          <h2 id={id} className={s.title}>{title}</h2>
          <p className={s.text}>{text}</p>
          {error && <p role="alert" className={s.error}>{error}</p>}
          <div className={s.buttons}>
            <Button onClick={onConfirm} loading={busy}>{confirm}</Button>
            <Button variant="ghost" onClick={onClose} disabled={busy}>{keep}</Button>
          </div>
        </div>
      )}
    </dialog>
  );
};
