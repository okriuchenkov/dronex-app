'use client';

import { listPayments, useApi, type Payment } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';

import s from './TransactionsPage.module.css';

const usd = (n: number) => `$${n.toFixed(2)}`;
const uah = (n: number) => `₴${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const when = (iso: string) => new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const provider = (p: Payment) => (p.provider === 'mono' ? 'plata by mono' : p.cardLast4 ? `Demo card •••• ${p.cardLast4}` : 'Demo');

// Status is always text, the colour only helps: ok / bad / waiting.
function status(p: Payment): [string, 'ok' | 'bad' | 'wait'] {
  if (p.kind === 'refund') {
    if (p.status === 'success') return ['Refunded', 'ok'];
    return p.status === 'failure' ? ['Refund failed', 'bad'] : ['Pending', 'wait'];
  }
  if (p.status === 'success') return ['Paid', 'ok'];
  if (p.status === 'reversed') return ['Refunded', 'ok'];
  return p.status === 'failure' || p.status === 'expired' ? ['Failed', 'bad'] : ['Pending', 'wait'];
}

export const TransactionsPage = () => {
  const { data, error, reload } = useApi(listPayments, []);
  return (
    <div className={s.page}>
      <AppHeader title="Transactions" back="/home" />
      <main className={s.main}>
        {!data && (error ? <LoadError message="Couldn’t load transactions." onRetry={reload} /> : (
          <ul className={s.list} role="status" aria-label="Loading">
            {[0, 1, 2, 3].map((i) => (
              <li key={i} className={s.row} aria-hidden="true">
                <span className={`${s.icon} ${s.sk}`} />
                <div className={s.meta}><i className={`${s.skl} ${s.w60}`} /><i className={`${s.skl} ${s.w90}`} /></div>
                <div className={s.amount}><i className={`${s.skl} ${s.w40}`} /><i className={`${s.skl} ${s.w30}`} /></div>
              </li>
            ))}
          </ul>
        ))}
        {data && !data.length && <EmptyState title="No transactions yet" text="Payments and refunds show up here" />}
        {data && data.length > 0 && (
          <ul className={s.list}>
            {data.map((p) => {
              const refund = p.kind === 'refund';
              const [label, tone] = status(p);
              return (
                <li key={p.id} className={s.row}>
                  <span className={s.icon}><Icon src={refund ? '/icons/tx-down.svg' : '/icons/tx-up.svg'} size={24} /></span>
                  <div className={s.meta}>
                    <p className={s.line}><b>{refund ? 'Refund' : 'Payment'}</b><span className={s.number}>{p.trackingNumber}</span></p>
                    <small>{provider(p)} · {when(p.createdAt)}</small>
                  </div>
                  <div className={s.amount}>
                    <b className={refund ? s.plus : undefined}>{refund ? '+' : ''}{usd(p.amountUsd)}</b>
                    {p.amountUah !== null && <small>{uah(p.amountUah)}</small>}
                    <span className={s[tone]}>{label}</span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </main>
    </div>
  );
};
