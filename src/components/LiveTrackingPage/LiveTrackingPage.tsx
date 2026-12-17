'use client';

import { useEffect, useState, useSyncExternalStore } from 'react';

import Link from 'next/link';

import { ApiError, cancelOrder, getOrder, subscribeTracking, useApi, type OrderStatus, type Stage, type TrackingUpdate } from '@/api';
import { getTheme, subscribeTheme } from '@/lib/theme';

import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { ConfirmDialog } from '../ConfirmDialog/ConfirmDialog';
import { EmptyState } from '../EmptyState/EmptyState';
import { FlightEventRow } from '../FlightEventRow/FlightEventRow';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import { TakeoffCountdown } from '../TakeoffCountdown/TakeoffCountdown';
import TrackingMap from '../TrackingMap/TrackingMap';

import s from './LiveTrackingPage.module.css';


const labels: Record<Stage, string> = { accepted: 'Accepted', sent: 'Sent', arriving: 'Arriving', delivered: 'Delivered' };
const order: Stage[] = ['delivered', 'arriving', 'sent', 'accepted']; // newest on top, as in the mockup
// Times only: a re-opened delivered order must not show its (old) date.
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export const LiveTrackingPage = ({ orderId }: { orderId: string }) => {
  const { data: found, error } = useApi(() => getOrder(orderId), [orderId]);
  const [update, setUpdate] = useState<TrackingUpdate>();
  const [stale, setStale] = useState(false); // no tick and no answer for a while
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false); // «Cancel this order?» is open
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState('');
  const [cancelled, setCancelled] = useState<OrderStatus>(); // the answer of our own cancel
  const theme = useSyncExternalStore(subscribeTheme, getTheme, () => 'dark' as const);

  useEffect(() => subscribeTracking(orderId, setUpdate, setStale), [orderId]);

  if (error) {
    return (
      <div className={s.page}>
        <AppHeader title="Live tracking" back="/home" />
        <div className={s.empty}>
          <EmptyState title={error.status === 404 ? 'Order not found' : error.message} text="Check the link or go back" />
        </div>
      </div>
    );
  }
  const state = cancelled ?? found?.status;
  if (state === 'cancelling' || state === 'cancelled') {
    return (
      <div className={s.page}>
        <AppHeader title="Live tracking" back="/home" />
        <div className={s.empty}>
          <EmptyState title="Order cancelled" text={state === 'cancelling' ? 'Your refund is being processed' : 'The payment was refunded'} />
          <Link href="/transactions" className={s.link}>View transactions</Link>
        </div>
      </div>
    );
  }
  if (state === 'awaiting_payment' || state === 'payment_pending') {
    return (
      <div className={s.page}>
        <AppHeader title="Live tracking" back="/home" />
        <div className={s.empty}>
          <EmptyState title="Not paid yet" text="Pay for the order on the home screen to track it" />
        </div>
      </div>
    );
  }
  if (!found || !update) return <div className={s.page}><Spinner /></div>;

  // Cancel is offered only before the drone takes off
  const canCancel = update.status === 'in_progress' && update.stage === 'accepted';

  async function cancel() {
    setCancelling(true);
    setCancelError('');
    try {
      setCancelled((await cancelOrder(orderId)).status);
    } catch (e) {
      // 409: the order changed meanwhile (cancelled in another tab, the drone left): show what it really is now
      if (e instanceof ApiError && e.status === 409) {
        const now = await getOrder(orderId).catch(() => undefined);
        if (now && (now.status === 'cancelling' || now.status === 'cancelled')) setCancelled(now.status);
      }
      setCancelError(e instanceof ApiError ? e.message : 'Something went wrong, try again');
    }
    setCancelling(false);
  }

  return (
    <div className={s.page}>
      <TrackingMap route={update.route} position={update.position} theme={theme} />
      <div className={s.top}>
        {/* dark like the header in both themes; not on .top itself, the side menu inside follows the page theme */}
        <div className={s.fade} data-theme="dark" aria-hidden="true" />
        <AppHeader title="Live tracking" back="/home" />
        <p className={s.address} data-theme="dark">{found.address}</p>
      </div>
      <section className={s.panel} aria-label="Delivery status">
        <button type="button" className={s.handle} aria-expanded={open} aria-label="Delivery steps" onClick={() => setOpen(!open)} />
        <div className={s.eta}>
          <span className={s.etaLabel}>Estimated time</span>
          <span className={s.etaTime}>{time(update.eta)}</span>
        </div>
        {stale && <p role="status" className={s.stale}>No live updates. Trying again…</p>}
        {update.events.length > 0 && (
          <ul className={s.events} aria-label="Flight events">
            {/* Estimated time before event i = now minus the delays of event i and the later ones; newest on top */}
            {update.events.map((e, i) => (
              <FlightEventRow key={e.at} event={e} from={time(new Date(+new Date(update.eta) - update.events.slice(i).reduce((n, x) => n + x.delayS * 1000, 0)).toISOString())} />
            )).reverse()}
          </ul>
        )}
        {canCancel && <TakeoffCountdown departsAt={update.departsAt} />}
        <ul className={`${s.steps} ${open ? s.open : ''}`}>
          {order.map((stage) => {
            const at = update.stages.find((x) => x.stage === stage)?.at;
            const current = stage === update.stage;
            return (
              <li key={stage} className={`${s.step} ${current ? s.current : ''} ${at ? '' : s.pending}`} aria-current={current ? 'step' : undefined}>
                <span className={s.stepIcon}><Icon src={`/icons/step-${stage}.svg`} size={24} /></span>
                <span className={s.stepName}>{labels[stage]}</span>
                <span>{at ? time(at) : stage === 'delivered' ? `~${time(update.eta)}` : ''}</span>
              </li>
            );
          })}
        </ul>
        <Link href={`/assistant?q=${encodeURIComponent(`Where is my parcel ${found.trackingNumber}?`)}`} className={s.ask}>
          <Icon src="/icons/drone.svg" size={22} />
          Ask about this order
        </Link>
        {canCancel && (
          <>
            <Button variant="danger" onClick={() => setAsking(true)}>Cancel order</Button>
            <p className={s.help}>Need another address? Cancel for a full refund and order again.</p>
          </>
        )}
      </section>
      <ConfirmDialog
        open={asking}
        title="Cancel this order?"
        text={`The drone hasn't taken off yet. You'll get a full refund of $${(found.amount - (found.discount ?? 0) + found.taxes).toFixed(2)}.`}
        confirm="Cancel order"
        keep="Keep order"
        busy={cancelling}
        error={cancelError}
        onConfirm={cancel}
        onClose={() => { setAsking(false); setCancelError(''); }}
      />
    </div>
  );
};
