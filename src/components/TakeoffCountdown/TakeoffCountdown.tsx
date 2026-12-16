'use client';

import { useEffect, useState } from 'react';

import s from './TakeoffCountdown.module.css';

const HOLD_MS = 30_000; // backend flight.HOLD_S: paid → departs

// «Takeoff in 0:24» with a bar; gone after the departure. The clock is the browser's: a few seconds of skew
// only move the number, the server decides whether a cancel still works.
export const TakeoffCountdown = ({ departsAt }: { departsAt: string }) => {
  const end = new Date(departsAt).getTime();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(t);
  }, []);
  const left = Math.max(0, end - now);
  if (!left) return null;
  const sec = Math.ceil(left / 1000);
  return (
    <div className={s.box} role="timer">
      <p className={s.row}><span>Takeoff in</span><b>{Math.floor(sec / 60)}:{String(sec % 60).padStart(2, '0')}</b></p>
      <div className={s.bar}><i style={{ width: `${Math.max(0, 100 - (left / HOLD_MS) * 100)}%` }} /></div>
      <small className={s.hint}>You can cancel for a full refund until the drone takes off.</small>
    </div>
  );
};
