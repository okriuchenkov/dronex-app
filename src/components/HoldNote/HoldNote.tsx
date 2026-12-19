'use client';

import { useEffect, useState } from 'react';

import { Icon } from '../Icon/Icon';

import s from './HoldNote.module.css';

const SHOW_MS = 5 * 60_000; // the note shows in the last 5 minutes of the hold, and after it

// The time left of an unpaid order's hold as the screens show it: nothing, "4:32", or expired.
function useLeft(heldUntil?: string | null): number | undefined {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!heldUntil) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [heldUntil]);
  return heldUntil ? Date.parse(heldUntil) - now : undefined;
}

const clock = (ms: number) => {
  const sec = Math.ceil(ms / 1000);
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
};

// variant "card": one line under the order on the home screen; "sheet": a block with the consequence, on the payment sheet.
export const HoldNote = ({ heldUntil, variant }: { heldUntil?: string | null; variant: 'card' | 'sheet' }) => {
  const left = useLeft(heldUntil);
  if (left === undefined || left > SHOW_MS) return null;
  const expired = left <= 0;
  const text = expired ? 'Reservation expired' : `Reserved for ${clock(left)} more`;
  const icon = <Icon src={expired ? '/icons/alert.svg' : '/icons/clock.svg'} size={variant === 'card' ? 16 : 20} />;
  if (variant === 'card') return <span className={`${s.line} ${expired ? s.expired : s.soon}`}>{icon}{text}</span>;
  return (
    <div className={`${s.block} ${expired ? s.expired : ''}`}>
      {icon}
      <div>
        {/* the second-by-second text is hidden from screen readers; the status below changes once a minute */}
        {expired ? <b role="status">{text}</b> : <b aria-hidden="true">{text}</b>}
        <span>{expired ? 'Your goods were released. We check them again when you pay.' : 'After that your goods may go to another buyer. Paying adds 15 minutes.'}</span>
        {!expired && <span className={s.sr} role="status">Reserved for {Math.ceil(left / 60_000)} more min</span>}
      </div>
    </div>
  );
};
