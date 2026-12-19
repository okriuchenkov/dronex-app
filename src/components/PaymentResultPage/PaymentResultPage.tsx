'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';

import { ApiError, checkPayment, getOrder, quote, type Order } from '@/api';

import { Button } from '../Button/Button';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';
import { PaymentSheet } from '../PaymentSheet/PaymentSheet';
import { Spinner } from '../Spinner/Spinner';

import s from './PaymentResultPage.module.css';

const POLL_MS = 2000;
const GIVE_UP_MS = 120_000; // still pending after this: stop asking, say so

// Where plata by mono sends the browser back: waits for the answer (the webhook, or our own check with mono),
// then goes to the tracking (paid) or offers to pay again (declined).
export const PaymentResultPage = ({ orderId }: { orderId: string }) => {
  const router = useRouter();
  const [order, setOrder] = useState<Order>();
  const [error, setError] = useState<ApiError>();
  const [paying, setPaying] = useState(false);
  const [gaveUp, setGaveUp] = useState(false);

  useEffect(() => {
    let stopped = false;
    const since = Date.now();
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        let o = await getOrder(orderId);
        if (o.status === 'payment_pending') o = await checkPayment(orderId).catch(() => o);
        if (stopped) return;
        setOrder(o);
        setError(undefined);
        if (o.status === 'awaiting_payment') return; // declined: nothing more to wait for
        if (o.status !== 'payment_pending') return router.replace(`/track/${orderId}`);
      } catch (e) {
        if (stopped) return;
        setError(e instanceof ApiError ? e : new ApiError(500, 'Something went wrong'));
        if (e instanceof ApiError && e.status === 404) return;
      }
      if (Date.now() - since > GIVE_UP_MS) return setGaveUp(true);
      timer = setTimeout(poll, POLL_MS);
    };
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [orderId, router]);

  if (error?.status === 404) {
    return <div className={s.page}><EmptyState title="Order not found" text="Check the link or go back" /></div>;
  }
  if (order?.status === 'awaiting_payment') {
    return (
      <div className={s.page}>
        <div className={s.center}>
          <span className={`${s.icon} ${s.err}`}><Icon src="/close_menu_icon.svg" size={28} /></span>
          <h1 className={s.title}>Payment didn&apos;t go through</h1>
          <p className={s.text}>The payment was declined or cancelled. You haven&apos;t been charged.</p>
        </div>
        <div className={s.bottom}>
          <Button onClick={() => setPaying(true)}>Pay ${quote(order).total.toFixed(2)}</Button>
          <Link href="/home" className={s.back}>Back to home</Link>
        </div>
        {paying && <PaymentSheet order={order} open onClose={() => setPaying(false)} onPaid={() => router.replace(`/track/${orderId}`)} onCancelled={() => router.replace('/home')} />}
      </div>
    );
  }
  return (
    <div className={s.page}>
      <div className={s.center}>
        <span className={s.spin}><Spinner /></span>
        <h1 className={s.title}>Confirming payment…</h1>
        <p className={s.text}>We&apos;re waiting for plata by mono to confirm it. This usually takes a few seconds. Please keep this page open.</p>
        {gaveUp && <p className={s.text}>This is taking longer than usual. We&apos;ll keep your order safe: check its status later.</p>}
      </div>
      {gaveUp && (
        <div className={s.bottom}>
          <Link href={`/track/${orderId}`} className={s.back}>Open order</Link>
          <Link href="/home" className={s.back}>Back to home</Link>
        </div>
      )}
    </div>
  );
};
