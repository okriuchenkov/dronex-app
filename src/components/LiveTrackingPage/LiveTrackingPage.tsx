'use client';

import dynamic from 'next/dynamic';
import { useEffect, useState, useSyncExternalStore } from 'react';

import { getOrder, subscribeTracking, useApi, type Stage, type TrackingUpdate } from '@/api';
import { route } from '@/api/fixtures/route';
import { getTheme, subscribeTheme } from '@/lib/theme';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';

import s from './LiveTrackingPage.module.css';

// mapbox-gl needs window: client only.
const TrackingMap = dynamic(() => import('../TrackingMap/TrackingMap'), { ssr: false });

const labels: Record<Stage, string> = { accepted: 'Accepted', sent: 'Sent', arriving: 'Arriving', delivered: 'Delivered' };
const order: Stage[] = ['delivered', 'arriving', 'sent', 'accepted']; // newest on top, as in the mockup
// Times only: the fixtures carry 2023 dates, a re-opened delivered order must not show them.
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
        <EmptyState title={error.status === 404 ? 'Order not found' : error.message} text="Check the link or go back" />
      </div>
    );
  }
  if (!found || !update) return <div className={s.page}><Spinner /></div>;

  return (
    <div className={s.page}>
      <TrackingMap route={route} position={update.position} theme={theme} />
      <div className={s.top}>
        <AppHeader title="Live tracking" back="/home" />
        <p className={s.address}>{found.address}</p>
      </div>
      <section className={s.panel}>
        <button type="button" className={s.handle} aria-expanded={open} aria-label="Delivery steps" onClick={() => setOpen(!open)} />
        <div className={s.eta}>
          <span className={s.etaLabel}>Estimated time</span>
          <span className={s.etaTime}>{time(update.eta)}</span>
        </div>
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
