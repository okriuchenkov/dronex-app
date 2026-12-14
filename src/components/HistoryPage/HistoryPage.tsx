'use client';

import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';

import { listHistory, type Order } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { ParcelCard } from '../ParcelCard/ParcelCard';
import { Spinner } from '../Spinner/Spinner';
import { TextField } from '../TextField/TextField';

import s from './HistoryPage.module.css';

const PAGE = 10;
// Fixture dates are local time without zone (see src/api/fixtures/orders.ts).
const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: '2-digit', day: '2-digit', year: 'numeric' });
const month = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: 'long', year: 'numeric' });

export const HistoryPage = () => {
  const router = useRouter();
  const [query, setQuery] = useState('');
  const [items, setItems] = useState<Order[]>([]);
  const [total, setTotal] = useState<number>();
  const [busy, setBusy] = useState(true);
  const [failed, setFailed] = useState(false);
  const [note, setNote] = useState('');
  const run = useRef(0); // stale-response guard: the latest request wins
  const list = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const refocus = useRef<number | undefined>(undefined); // index of the first new card, set by Load more

  const load = useCallback((q: string, offset: number) => {
    const id = ++run.current;
    listHistory({ query: q, offset, limit: PAGE }).then(
      (r) => {
        if (id !== run.current) return;
        setItems((prev) => (offset ? [...prev, ...r.items] : r.items));
        setTotal(r.total);
        setBusy(false);
        if (offset) setNote(`${r.items.length} more deliveries loaded, ${offset + r.items.length} of ${r.total} shown`);
      },
      () => id === run.current && (setFailed(true), setBusy(false)),
    );
  }, []);

  useEffect(() => { load('', 0); }, [load]);

  // Every user action goes through here: busy/failed are set by the caller, the first load starts busy.
  const start = (q: string, offset: number) => {
    setBusy(true);
    setFailed(false);
    load(q, offset);
  };

  const search = (q: string) => {
    setQuery(q);
    setItems([]);
    setTotal(undefined);
    setNote('');
    start(q, 0);
  };

  // After Load more: the button keeps focus while it exists; when the list ended it is gone, so move to the first new card.
  useEffect(() => {
    if (busy || refocus.current === undefined) return;
    if (!more.current) list.current?.querySelectorAll<HTMLElement>('article button')[refocus.current]?.focus();
    refocus.current = undefined;
  }, [busy, items]);

  const searching = query.trim() !== '';
  const hasMore = total !== undefined && items.length < total;
  const loadMore = () => {
    if (busy) return;
    refocus.current = items.length;
    start(query, items.length);
  };

  const groups: { key: string; title: string; orders: Order[] }[] = [];
  for (const o of items) {
    const key = o.createdAt.slice(0, 7);
    if (groups.at(-1)?.key === key) groups.at(-1)!.orders.push(o);
    else groups.push({ key, title: month(o.createdAt), orders: [o] });
  }

  return (
    <div className={s.page}>
      <AppHeader title="Tracking history" back="/home" />
      <main className={s.main}>
        <div className={s.search}>
          <TextField value={query} onChange={search} placeholder="Search by number or store" type="search" variant="pill" inputMode="search" />
        </div>
        <p className={s.sr} role="status">{note}</p>
        {total === undefined && busy && <div className={s.center}><Spinner /></div>}
        {total === undefined && failed && (
          <div className={s.more}>
            <p role="alert" className={s.error}>Couldn’t load deliveries.</p>
            <button type="button" className={s.btn} onClick={() => start(query, 0)}>Try again</button>
          </div>
        )}
        {total === 0 && !searching && <EmptyState title="No deliveries yet" text="Delivered orders show up here" />}
        {total === 0 && searching && (
          <div className={s.empty}>
            <EmptyState title="Nothing found" text="Check the number or store name" />
            <button type="button" className={`${s.btn} ${s.clear}`} onClick={() => search('')}>Clear search</button>
          </div>
        )}
        <div ref={list}>
          {groups.map((g) => (
            <section key={g.key} aria-labelledby={`m-${g.key}`} className={s.group}>
              <h2 id={`m-${g.key}`} className={s.month}>{g.title}</h2>
              <div className={s.cards}>
                {g.orders.map((o) => (
                  <ParcelCard key={o.id} category={o.category} shop={o.shop} trackingNumber={o.trackingNumber}
                    meta={date(o.createdAt)} metaKind="date" action="details" onAction={() => router.push(`/track/${o.id}`)} />
                ))}
              </div>
            </section>
          ))}
        </div>
        {total !== undefined && (hasMore || failed) && (
          <div className={s.more}>
            {failed && <p role="alert" className={s.error}>Couldn’t load more deliveries.</p>}
            {/* aria-disabled, not disabled: a disabled button would drop keyboard focus mid-load */}
            <button ref={more} type="button" className={s.btn} aria-disabled={busy} aria-busy={busy || undefined} onClick={loadMore}>
              {busy ? <><Spinner /> Loading…</> : failed ? 'Try again' : 'Load more'}
            </button>
          </div>
        )}
        {total !== undefined && total > 0 && !hasMore && !failed && <p className={s.end}>All deliveries loaded</p>}
      </main>
    </div>
  );
};
