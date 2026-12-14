'use client';

import { useEffect, useId, useRef, useState } from 'react';

import { getRating, saveRating } from '@/lib/prefs';

import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';

import s from './RateUsDialog.module.css';

const labels = ['Poor', 'Fair', 'Good', 'Very good', 'Excellent'];
const stars = [1, 2, 3, 4, 5] as const;

const Star = ({ filled }: { filled: boolean }) => (
  <svg width="32" height="32" viewBox="0 0 24 23" aria-hidden="true">
    <path
      d="M12 .5l3.39 7.34 8.02.95-5.93 5.49 1.58 7.93L12 18.26 4.95 22.21l1.58-7.93L.59 8.79l8.03-.95z"
      fill={filled ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
  </svg>
);

// Native <dialog>: showModal() gives focus trap and Esc; the caller returns focus in onClose.
// Content is mounted only while open, so a reopened dialog starts from the saved rating.
export const RateUsDialog = ({ open, onClose, onClosed }: { open: boolean; onClose: () => void; onClosed?: () => void }) => {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [value, setValue] = useState<number | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      setValue(getRating());
      setDone(false);
      d.showModal();
    }
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={s.dialog}
      aria-label="Rate Us"
      onClose={onClosed} // after the native focus restore, so the caller can move focus itself
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      {open && (
        <div className={s.content}>
          <button type="button" className={s.x} aria-label="Close dialog" onClick={onClose}>
            <Icon src="/close_menu_icon.svg" size={20} />
          </button>
          {done ? (
            <>
              <span className={s.check} aria-hidden="true">✓</span>
              <h2 id={titleId} className={s.title}>Thank you!</h2>
              <p className={s.text}>Your rating: {value} of 5</p>
              {/* Submit is gone: focus would fall to <body> */}
              <Button onClick={onClose} autoFocus>Close</Button>
            </>
          ) : (
            <>
              <h2 id={titleId} className={s.title}>Rate Us</h2>
              <p className={s.text}>How was your experience with Dronex?</p>
              <div className={s.stars} role="radiogroup" aria-labelledby={titleId}>
                {stars.map((n) => (
                  <label key={n} className={`${s.star} ${value && n <= value ? s.on : ''}`}>
                    <input
                      type="radio"
                      name="rating"
                      className={s.input}
                      checked={value === n}
                      aria-label={`${n} ${n === 1 ? 'star' : 'stars'}`}
                      onChange={() => setValue(n)}
                    />
                    <Star filled={!!value && n <= value} />
                  </label>
                ))}
              </div>
              <p className={s.label} aria-live="polite">{value ? labels[value - 1] : ' '}</p>
              <Button
                disabled={!value}
                onClick={() => {
                  saveRating(value as 1 | 2 | 3 | 4 | 5);
                  setDone(true);
                }}
              >
                Submit
              </Button>
            </>
          )}
        </div>
      )}
    </dialog>
  );
};
