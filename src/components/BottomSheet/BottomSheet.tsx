'use client';

import { useEffect, useId, useRef, type ReactNode } from 'react';

import s from './BottomSheet.module.css';

interface BottomSheetProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  sub?: ReactNode; // a muted line under the title
  children: ReactNode;
}

// Native <dialog>: showModal() gives focus trap, focus restore, Esc (cancel) and ::backdrop.
export const BottomSheet = ({ open, onClose, title, sub, children }: BottomSheetProps) => {
  const titleId = useId();
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (!open) {
      if (d.open) d.close();
      return;
    }
    // Callers often unmount an open sheet (`{paying && <Sheet open />}`): the browser restores focus only on close(), so do it here too
    const opener = d.contains(document.activeElement) ? null : document.activeElement; // not a dialog element on a repeated effect run (Strict Mode)
    if (!d.open) d.showModal();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
    };
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={s.sheet}
      aria-labelledby={title ? titleId : undefined}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      {open && (
        <div className={s.content}>
          <span className={s.handle} aria-hidden="true" />
          {title && <h2 id={titleId} className={s.title}>{title}</h2>}
          {sub && <p className={s.sub}>{sub}</p>}
          {children}
        </div>
      )}
    </dialog>
  );
};
