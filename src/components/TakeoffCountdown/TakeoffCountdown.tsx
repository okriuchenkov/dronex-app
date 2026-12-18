'use client';

import { useEffect, useState } from 'react';

import s from './TakeoffCountdown.module.css';

const HOLD_MS = 30_000; // backend flight.HOLD_S: paid → departs when a drone is free
const time = (ms: number) => new Date(ms).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

// «Takeoff in 0:24» with a bar from the payment to the takeoff; gone after the departure. A takeoff later than the usual hold
// means every drone was busy: the box says when it leaves. The clock is the browser's: a few seconds of skew
// only move the number, the server decides whether a cancel still works.
export const TakeoffCountdown = ({ paidAt, departsAt }: { paidAt: string; departsAt: string }) => {
  const end = new Date(departsAt).getTime();
  const total = Math.max(HOLD_MS, end - new Date(paidAt).getTime());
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
      {total > HOLD_MS && <p className={s.why}>All drones are busy. Yours leaves at <b>{time(end)}</b></p>}
      <p className={s.row}><span>Takeoff in</span><b>{Math.floor(sec / 60)}:{String(sec % 60).padStart(2, '0')}</b></p>
      <div className={s.bar}><i style={{ width: `${Math.max(0, 100 - (left / total) * 100)}%` }} /></div>
      <small className={s.hint}>You can cancel for a full refund until the drone takes off.</small>
    </div>
  );
};
