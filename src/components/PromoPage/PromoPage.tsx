'use client';

import Image from 'next/image';
import { useState } from 'react';

import { listOrders, listPromos, useApi, type Order, type Promo } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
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

export const PromoPage = () => {
  const { data: promos } = useApi(listPromos, []);
  const { data: awaiting, loading } = useApi(() => listOrders('awaiting_payment'), []);
  const [paying, setPaying] = useState<{ order: Order; promo: Promo }>();
  const [note, setNote] = useState('');

  function apply(promo: Promo) {
    // A promo is for its own shop's orders (shop names are unique); the server refuses any other order with a 422.
    // ponytail: applies to the shop's first order awaiting payment; add an order picker when there can be several
    const order = awaiting?.find((o) => o.shop === promo.shop);
    // each promo once per user: the server refuses a second use too (the sheet shows that error)
    setNote(promo.used ? 'Promo already used' : order ? '' : `No ${promo.shop} orders awaiting payment`);
    if (order && !promo.used) setPaying({ order, promo });
  }

  return (
    <div className={s.page}>
      <AppHeader title="Promos" />
      <main className={s.main}>
        {!promos && <Spinner />}
        {promos && (
          <ul className={s.list}>
            {promos.map((p) => (
              <li key={p.id}>
                <button type="button" className={s.card} onClick={() => apply(p)} disabled={loading}>
                  <Image className={s.logo} src={p.logo} width={48} height={48} alt="" />
                  <span className={s.info}>
                    <span className={s.shop}>{p.shop}</span>
                    <span className={s.title}>{p.title}</span>
                    <span className={s.dates}>{date(p.validFrom)} - {date(p.validTo)}</span>
                  </span>
                  <span className={s.go}><Icon src="/icons/link.svg" size={22} /></span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <p role="status" className={s.status}>{note}</p>
      </main>
      {paying && (
        <PaymentSheet
          order={paying.order}
          promo={paying.promo}
          open
          onClose={() => setPaying(undefined)}
          onPaid={() => setPaying(undefined)}
        />
      )}
      <TabBar active="promo" />
    </div>
  );
};
