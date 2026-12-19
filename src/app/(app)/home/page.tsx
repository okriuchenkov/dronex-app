'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';

import { listOrders, matchesQuery, useApi, type Order } from '@/api';
import { HOLD_MS } from '@/lib/flight';
import { AppHeader } from '@/components/AppHeader/AppHeader';
import { Icon } from '@/components/Icon/Icon';
import { EmptyState } from '@/components/EmptyState/EmptyState';
import { HoldNote } from '@/components/HoldNote/HoldNote';
import { LoadError } from '@/components/LoadError/LoadError';
import { ParcelCard } from '@/components/ParcelCard/ParcelCard';
import { PaymentSheet } from '@/components/PaymentSheet/PaymentSheet';
import { Section } from '@/components/Section/Section';
import { Spinner } from '@/components/Spinner/Spinner';
import { TabBar } from '@/components/TabBar/TabBar';

import s from './page.module.css';

const sections = [
  { status: 'awaiting_payment', title: 'Expecting payment', action: 'pay', empty: 'All paid', text: 'No orders are waiting for payment' },
  { status: 'in_progress', title: 'Current activity', action: 'track', empty: 'No active deliveries', text: 'Paid orders show up here' },
  { status: 'delivered', title: 'Tracking history', action: 'details', empty: 'No deliveries yet', text: 'Delivered orders show up here' },
] as const;

const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: '2-digit', day: '2-digit', year: 'numeric' });
// Paid, and the drone leaves later than the usual hold: every drone was busy.
const waiting = (o: Order) => !!(o.paidAt && o.departsAt && Date.parse(o.departsAt) > Date.now() && Date.parse(o.departsAt) - Date.parse(o.paidAt) > HOLD_MS);
const TOAST_MS = 6000;
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export default function Home() {
  const router = useRouter();
  const [query, setQuery] = useState('');
  const [paying, setPaying] = useState<Order>();
  const [toast, setToast] = useState(false); // "Order cancelled", after the payment sheet cancelled one
  const [tapped, setTapped] = useState<string>(); // order id: the order is looked up again in the fresh list
  const { data: orders, loading, error, reload } = useApi(() => listOrders(), []);
  const found = orders?.filter((o) => matchesQuery(o, query)) ?? [];
  const searching = query.trim() !== '';

  // A tap on Pay during a refetch (a realtime message starts one) is not lost: it is applied to the fresh list when it arrives.
  // The old list keeps a just-paid order meanwhile, so the sheet opens only if the order is still unpaid.
  // (a failed refetch also ends `loading`: the tap is then applied to the old data, which is acceptable)
  if (tapped && !loading) {
    setTapped(undefined);
    const fresh = orders?.find((o) => o.id === tapped);
    if (fresh && (fresh.status === 'awaiting_payment' || fresh.status === 'payment_pending')) setPaying(fresh);
  }

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(false), TOAST_MS);
    return () => clearTimeout(t);
  }, [toast]);

  return (
    <div className={s.page}>
      <AppHeader search={{ value: query, onChange: setQuery }} />
      <main className={s.main}>
        <Link href="/assistant" className={s.ask}>
          <span className={s.askAv} data-theme="dark"><Icon src="/icons/drone.svg" size={26} /></span>
          <span className={s.askText}><b>Ask the assistant</b><small>Where is my parcel? Why is it late?</small></span>
          <Icon src="/icons/chevron-right.svg" size={20} />
        </Link>
        {!orders && (error ? <LoadError what="orders" onRetry={reload} /> : <Spinner />)}
        {orders && searching && !found.length && <EmptyState title="Nothing found" text="Check the tracking number" />}
        {orders && sections.map(({ status, title, action, empty, text }) => {
          // an open mono invoice is still waiting for payment: Pay hands back the same invoice
          const byStatus = found.filter((o) => o.status === status || (status === 'awaiting_payment' && o.status === 'payment_pending'));
          // delivered: the 3 newest by date, the rest is on /history
          const list = status === 'delivered' ? byStatus.sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, 3) : byStatus;
          if (searching && !list.length) return null;
          return (
            <Section key={status} title={title} action={status === 'delivered' ? { label: 'Show all', href: '/history' } : undefined}>
              {list.length ? list.map((o) => (
                <ParcelCard
                  key={o.id}
                  category={o.category}
                  shop={o.shop}
                  trackingNumber={o.trackingNumber}
                  meta={status === 'in_progress' ? (waiting(o) ? `Leaves ${time(o.departsAt!)}` : time(o.eta ?? o.createdAt)) : date(o.createdAt)}
                  note={status === 'in_progress' ? (waiting(o) ? 'Waiting for a drone' : undefined) : status === 'awaiting_payment' ? <HoldNote variant="card" heldUntil={o.heldUntil} /> : undefined}
                  metaKind={status === 'in_progress' ? 'time' : 'date'}
                  action={action}
                  onAction={() => (action === 'pay' ? (loading ? setTapped(o.id) : setPaying(o)) : router.push(`/track/${o.id}`))}
                />
              )) : <EmptyState title={empty} text={text} />}
            </Section>
          );
        })}
      </main>
      {paying && <PaymentSheet order={paying} open onClose={() => setPaying(undefined)} onPaid={() => setPaying(undefined)} onCancelled={() => { setPaying(undefined); setToast(true); }} />}
      {toast && (
        <p role="status" className={s.toast}>
          <Icon src="/icons/check-circle.svg" size={22} />Order cancelled. You were not charged
        </p>
      )}
      <TabBar active="home" />
    </div>
  );
}
