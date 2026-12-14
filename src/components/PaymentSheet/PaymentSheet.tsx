'use client';

import Link from 'next/link';
import { useState, type FormEvent } from 'react';

import { ApiError, listCards, payOrder, quote, useApi, type Order, type Promo } from '@/api';

import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import { TextField } from '../TextField/TextField';

import s from './PaymentSheet.module.css';

interface PaymentSheetProps {
  order: Order;
  promo?: Promo;
  open: boolean;
  onClose: () => void;
  onPaid: (o: Order) => void;
}

const usd = (n: number) => `$${Number.isInteger(n) ? n : n.toFixed(2)}`;

type FormProps = Omit<PaymentSheetProps, 'open' | 'onClose'> & { busy: boolean; setBusy: (b: boolean) => void };

export const PaymentSheet = ({ open, onClose, ...props }: PaymentSheetProps) => {
  const [busy, setBusy] = useState(false);
  // No closing mid-payment: Esc/backdrop + reopen would be a second way to pay twice.
  return (
    <BottomSheet open={open} onClose={() => !busy && onClose()} title="Payment">
      {/* rendered only while open: the CVV lives in this form's state and is dropped on close */}
      <PaymentForm {...props} busy={busy} setBusy={setBusy} />
    </BottomSheet>
  );
};

const PaymentForm = ({ order, promo, onPaid, busy, setBusy }: FormProps) => {
  const { data: cards } = useApi(listCards, []);
  const card = cards?.find((c) => c.isDefault) ?? cards?.[0];
  const [cvv, setCvv] = useState('');
  const [error, setError] = useState<ApiError>();
  const q = quote(order, promo);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !card) return;
    setBusy(true);
    setError(undefined);
    try {
      onPaid(await payOrder(order.id, { cardId: card.id, cvv, promoId: promo?.id }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(500, 'Something went wrong'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={s.form} onSubmit={submit} noValidate>
      <div className={s.cvv}>
        <p className={s.card}>
          {!cards ? <Spinner /> : card ? `Credit card: **** **** **** ${card.last4}` : <Link href="/profile/cards/new">Add a credit card</Link>}
        </p>
        <TextField
          value={cvv}
          onChange={setCvv}
          placeholder="Enter CVV"
          type="password"
          inputMode="numeric"
          autoComplete="cc-csc"
          name="cvv"
          error={error?.field === 'cvv' ? error.message : undefined}
          trailing={card?.brand === 'visa' ? <Icon src="/visa_logo_icon.svg" size={54} label="Visa" /> : card && <span>Mastercard</span>}
        />
      </div>

      <Link href="/promo" className={s.promo}>
        <span className={promo ? undefined : s.placeholder}>{promo ? `${promo.shop} ${promo.title}` : 'Promocode'}</span>
        <span className={s.go}><Icon src="/arrow_icon.svg" size={14} /></span>
      </Link>

      <dl className={s.totals}>
        <div><dt>Amount:</dt><dd>{usd(q.amount)}</dd></div>
        {q.discount > 0 && <div><dt>Discount:</dt><dd>−{usd(q.discount)}</dd></div>}
        <div><dt>Taxes:</dt><dd>{usd(q.taxes)}</dd></div>
      </dl>

      <Button type="submit" loading={busy} disabled={!card}>Pay {usd(q.total)}</Button>
      {error && error.field !== 'cvv' && <p role="alert" className={s.error}>{error.message}</p>}
    </form>
  );
};
