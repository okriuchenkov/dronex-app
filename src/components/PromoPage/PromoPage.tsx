'use client';

import Image from 'next/image';
import { useState } from 'react';

import { listOrders, listPromos, quote, useApi, type Order, type Promo } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Icon } from '../Icon/Icon';
import { PaymentSheet } from '../PaymentSheet/PaymentSheet';
import { Spinner } from '../Spinner/Spinner';
import { TabBar } from '../TabBar/TabBar';

import s from './PromoPage.module.css';

// '2023-06-06' → '06/06/2023' without Date: a date-only ISO string parses as UTC and can shift a day.
const date = (iso: string) => {
  const [y, m, d] = iso.split('-');
  return `${m}/${d}/${y}`;
};

const usd = (n: number) => `$${n.toFixed(2)}`;

// `orderId` comes from the address (the payment sheet's "Promocode" link) and is only a hint:
// it counts when it is one of the user's unpaid orders, otherwise the screen is the tab-bar one.
export const PromoPage = ({ orderId }: { orderId?: string }) => {
  const { data: promos, loading: promosLoading } = useApi(listPromos, []);
  const { data: awaiting, loading } = useApi(() => listOrders('awaiting_payment'), []);
  const [paying, setPaying] = useState<{ order: Order; promo?: Promo }>();
  const [choosing, setChoosing] = useState<{ orders: Order[]; promo: Promo }>();
  const [note, setNote] = useState('');
  const [tapped, setTapped] = useState<string>(); // id: the promo itself is looked up again, its `used` may have changed
  const order = awaiting?.find((o) => o.id === orderId);
  // A promo is for its own shop's orders (shop names are unique); the server refuses any other order with a 422.
  const usable = promos?.filter((p) => !order || p.shop === order.shop) ?? [];
  const others = promos?.filter((p) => !usable.includes(p)) ?? [];

  function apply(promo: Promo) {
    const orders = order ? [order] : (awaiting ?? []).filter((o) => o.shop === promo.shop); // newest first
    // each promo once per user: the server refuses a second use too (the sheet shows that error)
    setNote(promo.used ? 'Promo already used' : orders.length ? '' : `No ${promo.shop} orders awaiting payment`);
    if (promo.used) return;
    if (orders.length === 1) setPaying({ order: orders[0], promo });
    if (orders.length > 1) setChoosing({ orders, promo });
  }

  // A tap during a refetch (a realtime message starts one) is not lost: it is applied to the fresh list when it arrives.
  // `awaiting` keeps the old list meanwhile and a just-paid order would still be in it.
  // (a failed refetch also ends `loading`: the tap is then applied to the old data, which is acceptable)
  if (tapped && !loading && !promosLoading) {
    setTapped(undefined);
    const fresh = promos?.find((p) => p.id === tapped);
    if (fresh) apply(fresh);
  }

  const card = (p: Promo, off?: boolean) => (
    <li key={p.id}>
      <button
        type="button"
        className={`${s.card} ${off ? s.off : p.used ? s.used : ''}`}
        // not `disabled`: the card stays focusable, a tap or Enter says why it does not apply
        aria-disabled={off || undefined}
        onClick={() => (off ? setNote(`This promo is for ${p.shop} orders. Order ${order!.trackingNumber} is from ${order!.shop}.`) : (loading || promosLoading ? setTapped(p.id) : apply(p)))}
      >
        <Image className={s.logo} src={p.logo} width={48} height={48} alt="" />
        <span className={s.info}>
          <span className={s.shop}>{p.shop}</span>
          <span className={s.title}>{p.title}</span>
          <span className={s.dates}>{date(p.validFrom)} - {date(p.validTo)}</span>
        </span>
        {!off && (p.used ? <span className={s.tag}>Used</span> : <span className={s.go} data-testid="promo-link"><Icon src="/icons/link.svg" size={22} /></span>)}
      </button>
    </li>
  );

  return (
    <div className={s.page}>
      {/* Back: the sheet of the order the user came from, without a promo */}
      <AppHeader title="Promos" back={order && (() => setPaying({ order }))} />
      <main className={s.main}>
        {/* with an order in the address the list waits for the orders too, so it is not regrouped on screen */}
        {!promos || (orderId && !awaiting && loading) ? <Spinner /> : (
          <>
            {order && <p className={s.for}><small>Promo for order</small><span><b>{order.trackingNumber}</b> · {order.shop}</span></p>}
            {order && !usable.length && <p className={s.none}>No promos for {order.shop} right now.</p>}
            <ul className={s.list}>{usable.map((p) => card(p))}</ul>
            {others.length > 0 && (
              <>
                <h2 className={s.group}>Not for this order</h2>
                <ul className={s.list}>{others.map((p) => card(p, true))}</ul>
              </>
            )}
          </>
        )}
        <p role="status" className={s.status}>{note}</p>
      </main>
      <BottomSheet open={!!choosing} onClose={() => setChoosing(undefined)} title="Choose an order" sub={choosing && `${choosing.promo.shop} ${choosing.promo.title}`}>
        <ul className={s.orders}>
          {choosing?.orders.map((o) => (
            <li key={o.id}>
              <button
                type="button"
                className={s.order}
                aria-label={`${o.trackingNumber}, ${o.shop}, ${usd(quote(o).total)}`}
                onClick={() => { setChoosing(undefined); setPaying({ order: o, promo: choosing.promo }); }}
              >
                <span className={s.text}><b>{o.trackingNumber}</b><small>{o.shop}</small></span>
                <span className={s.sum}>{usd(quote(o).total)}</span>
                <Icon src="/icons/chevron-right.svg" size={24} />
              </button>
            </li>
          ))}
        </ul>
      </BottomSheet>
      {paying && (
        <PaymentSheet
          order={paying.order}
          promo={paying.promo}
          open
          onClose={() => setPaying(undefined)}
          onPaid={() => setPaying(undefined)}
          onCancelled={() => setPaying(undefined)}
        />
      )}
      <TabBar active="promo" />
    </div>
  );
};
