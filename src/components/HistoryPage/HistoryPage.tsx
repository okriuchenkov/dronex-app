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
const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: '2-digit', day: '2-digit', year: 'numeric' });
const month = (iso: string) => new Date(iso).toLocaleDateString('en-US', { month: 'long', year: 'numeric' });

export const HistoryPage = () => {
  const router = useRouter();
  const [query, setQuery] = useState('');
  const [items, setItems] = useState<Order[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false); // the first page of the current query has arrived
  const [busy, setBusy] = useState(true);
  const [failed, setFailed] = useState(false);
  const [note, setNote] = useState('');
  const run = useRef(0); // stale-response guard: the latest request wins
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const list = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const refocus = useRef<number | undefined>(undefined); // index of the first new card, set by Load more

  const load = useCallback((q: string, from: string | null) => {
    const id = ++run.current;
    listHistory({ query: q, cursor: from, limit: PAGE }).then(
      (r) => {
        if (id !== run.current) return;
        setItems((prev) => (from ? [...prev, ...r.items] : r.items));
        setCursor(r.nextCursor);
        setLoaded(true);
        setBusy(false);
        if (from) setNote(`${r.items.length} more deliveries loaded`);
      },
      () => id === run.current && (setFailed(true), setBusy(false)),
    );
  }, []);

  useEffect(() => { load('', null); return () => clearTimeout(timer.current); }, [load]);

  // Every user action goes through here: busy/failed are set by the caller, the first load starts busy.
  const start = (q: string, from: string | null) => {
    setBusy(true);
    setFailed(false);
    load(q, from);
  };

  // Typing waits for a pause; a response to an earlier query is dropped (run bumps on every keystroke).
  const search = (q: string, now = false) => {
    setQuery(q);
    setItems([]);
    setCursor(null);
    setLoaded(false);
    setNote('');
    setBusy(true);
    setFailed(false);
    ++run.current;
    clearTimeout(timer.current);
    if (now) load(q, null);
    else timer.current = setTimeout(() => load(q, null), 300);
  };

  // After Load more: the button keeps focus while it exists; when the list ended it is gone, so move to the first new card.
  useEffect(() => {
    if (busy || refocus.current === undefined) return;
    if (!more.current) list.current?.querySelectorAll<HTMLElement>('article button')[refocus.current]?.focus();
    refocus.current = undefined;
  }, [busy, items]);

  const searching = query.trim() !== '';
  const hasMore = loaded && cursor !== null;
  const loadMore = () => {
    if (busy) return;
    refocus.current = items.length;
    start(query, cursor);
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
        <TextField value={query} onChange={search} placeholder="Search by number or store" type="search" variant="search" inputMode="search" />
        <p className={s.sr} role="status">{note}</p>
        {!loaded && busy && <div className={s.center}><Spinner /></div>}
        {!loaded && failed && (
          <div className={s.more}>
            <p role="alert" className={s.error}>Couldn’t load deliveries.</p>
            <button type="button" className={s.btn} onClick={() => search(query, true)}>Try again</button>
          </div>
        )}
        {loaded && !items.length && !searching && <EmptyState title="No deliveries yet" text="Delivered orders show up here" />}
        {loaded && !items.length && searching && (
          <div className={s.empty}>
            <EmptyState title="Nothing found" text="Check the number or store name" />
            <button type="button" className={`${s.btn} ${s.clear}`} onClick={() => search('', true)}>Clear search</button>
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
        {loaded && (hasMore || failed) && (
          <div className={s.more}>
            {failed && <p role="alert" className={s.error}>Couldn’t load more deliveries.</p>}
            {/* aria-disabled, not disabled: a disabled button would drop keyboard focus mid-load */}
            <button ref={more} type="button" className={s.btn} aria-disabled={busy} aria-busy={busy || undefined} onClick={loadMore}>
              {busy ? <><Spinner /> Loading…</> : failed ? 'Try again' : 'Load more'}
            </button>
          </div>
        )}
        {loaded && items.length > 0 && !hasMore && !failed && <p className={s.end}>All deliveries loaded</p>}
      </main>
    </div>
  );
};
