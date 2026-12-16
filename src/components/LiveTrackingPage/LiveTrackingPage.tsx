'use client';

import { useEffect, useState, useSyncExternalStore } from 'react';

import { getOrder, subscribeTracking, useApi, type Stage, type TrackingUpdate } from '@/api';
import { getTheme, subscribeTheme } from '@/lib/theme';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { FlightEventRow } from '../FlightEventRow/FlightEventRow';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import TrackingMap from '../TrackingMap/TrackingMap';

import s from './LiveTrackingPage.module.css';


const labels: Record<Stage, string> = { accepted: 'Accepted', sent: 'Sent', arriving: 'Arriving', delivered: 'Delivered' };
const order: Stage[] = ['delivered', 'arriving', 'sent', 'accepted']; // newest on top, as in the mockup
// Times only: a re-opened delivered order must not show its (old) date.
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export const LiveTrackingPage = ({ orderId }: { orderId: string }) => {
  const { data: found, error } = useApi(() => getOrder(orderId), [orderId]);
  const [update, setUpdate] = useState<TrackingUpdate>();
  const [open, setOpen] = useState(false);
  const theme = useSyncExternalStore(subscribeTheme, getTheme, () => 'dark' as const);

  useEffect(() => subscribeTracking(orderId, setUpdate), [orderId]);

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
  if (found?.status === 'awaiting_payment') {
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
        {update.events.length > 0 && (
          <ul className={s.events} aria-label="Flight events">
            {/* Estimated time before event i = now minus the delays of event i and the later ones; newest on top */}
            {update.events.map((e, i) => (
              <FlightEventRow key={e.at} event={e} from={time(new Date(+new Date(update.eta) - update.events.slice(i).reduce((n, x) => n + x.delayS * 1000, 0)).toISOString())} />
            )).reverse()}
          </ul>
        )}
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
      </section>
    </div>
  );
};
