'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import { onDelivered } from '@/api';

import s from './DeliveredToast.module.css';

const HIDE_MS = 6000;

// "Delivered" over any screen of the app: the server tells every tab of the user the moment an order lands.
export const DeliveredToast = () => {
  const [done, setDone] = useState<{ orderId: string; trackingNumber: string }>();

  useEffect(() => onDelivered(setDone), []);
  useEffect(() => {
    if (!done) return;
    const t = setTimeout(() => setDone(undefined), HIDE_MS);
    return () => clearTimeout(t);
  }, [done]);

  return (
    <div className={s.wrap} role="status">
      {done && (
        <div className={s.toast}>
          <span className={s.check} aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg>
          </span>
          <span className={s.text}>
            <b>Delivered</b>
            <small>{done.trackingNumber} has arrived</small>
          </span>
          <Link className={s.view} href={`/track/${done.orderId}`} onClick={() => setDone(undefined)}>View</Link>
        </div>
      )}
    </div>
  );
};
