'use client';

import Link from 'next/link';
import { useEffect, useRef, useState, type FormEvent } from 'react';

import { ApiError, listCards, getOrder, payOrder, payWithMono, quote, uahTotal, useApi, type Order, type Promo } from '@/api';

import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import { TextField } from '../TextField/TextField';

import { AddressChange } from './AddressChange';
import s from './PaymentSheet.module.css';

interface PaymentSheetProps {
  order: Order;
  promo?: Promo;
  open: boolean;
  onClose: () => void;
  onPaid: (o: Order) => void;
}

const usd = (n: number) => `$${Number.isInteger(n) ? n : n.toFixed(2)}`;

type FormProps = Omit<PaymentSheetProps, 'open'> & { busy: boolean; setBusy: (b: boolean) => void; editing: boolean; setEditing: (e: boolean) => void };

export const PaymentSheet = ({ open, onClose, ...props }: PaymentSheetProps) => {
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false); // the address step replaces the payment form
  // No closing mid-payment: Esc/backdrop + reopen would be a second way to pay twice.
  const close = () => !busy && onClose();
  const { trackingNumber, shop } = props.order;
  return (
    <BottomSheet open={open} onClose={close} title={editing ? 'Delivery address' : 'Payment'} sub={!editing && <><b>{trackingNumber}</b> · {shop}</>}>
      {/* rendered only while open: the CVV lives in this form's state and is dropped on close */}
      <PaymentForm {...props} onClose={close} busy={busy} setBusy={setBusy} editing={editing} setEditing={setEditing} />
    </BottomSheet>
  );
};

const PaymentForm = ({ order: first, promo, onPaid, onClose, busy, setBusy, editing, setEditing }: FormProps) => {
  // The order as the server has it: the list's copy may be old. A newer version (another tab, or our 409) shows the banner;
  // our own save moves `order` forward first, so the answer to the refetch is not newer than it.
  const [order, setOrder] = useState(first);
  const [changed, setChanged] = useState(false);
  const payRef = useRef<HTMLDivElement>(null);
  const fresh = useApi(() => getOrder(first.id), [first.id]);
  if (fresh.data && fresh.data.version > order.version) {
    setOrder(fresh.data);
    setChanged(true);
  }
  const { data: cards } = useApi(listCards, []);
  const card = cards?.find((c) => c.isDefault) ?? cards?.[0];
  const [method, setMethod] = useState<'mono' | 'card'>('mono');
  const [cvv, setCvv] = useState('');
  const [error, setError] = useState<ApiError>();
  const q = quote(order, promo);
  const uah = uahTotal(order, promo);

  // Back from the mono page out of the browser's cache: the sheet comes back as it was left, busy
  useEffect(() => {
    const back = (e: PageTransitionEvent) => e.persisted && setBusy(false);
    window.addEventListener('pageshow', back);
    return () => window.removeEventListener('pageshow', back);
  }, [setBusy]);

  // After "The order has changed" the new total must be on screen: the banner stays pinned on top, Pay is scrolled into view
  useEffect(() => {
    if (changed && !editing) payRef.current?.scrollIntoView({ block: 'nearest' });
  }, [changed, editing]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || (method === 'card' && !card)) return;
    setBusy(true);
    setError(undefined);
    setChanged(false);
    try {
      // always the version the sheet shows: a price the user did not see is never charged
      if (method === 'mono') {
        window.location.assign((await payWithMono(order.id, order.version, promo?.id)).pageUrl);
        return; // busy stays on until the page changes
      }
      onPaid(await payOrder(order.id, { cardId: card!.id, cvv, promoId: promo?.id, version: order.version }));
    } catch (err) {
      if (err instanceof ApiError && err.code === 'order_changed') {
        setChanged(true);
        fresh.reload();
        setBusy(false);
        return;
      }
      setError(err instanceof ApiError ? err : new ApiError(500, 'Something went wrong'));
    }
    setBusy(false);
  }

  if (editing) {
    return (
      <AddressChange
        order={order}
        busy={busy}
        setBusy={setBusy}
        onSaved={(o) => { setOrder(o); setChanged(false); setEditing(false); }}
        onChanged={() => { setChanged(true); fresh.reload(); setEditing(false); }}
        onKeep={() => setEditing(false)}
      />
    );
  }

  return (
    <form className={s.form} onSubmit={submit} noValidate>
      {changed && <p role="alert" className={s.banner}><b>The order has changed.</b>Check the new price.</p>}
      <div className={s.deliver}>
        <Icon src="/icons/pin.svg" size={22} />
        <div className={s.text}><small>Deliver to</small><b>{order.address}</b></div>
        <button type="button" className={s.link} aria-label="Change address" disabled={busy} onClick={() => setEditing(true)}>Change</button>
      </div>
      <fieldset className={s.group}>
        <legend className={s.legend}>Payment method</legend>
        <label className={s.opt}>
          <input type="radio" name="method" className={s.input} checked={method === 'mono'} onChange={() => setMethod('mono')} />
          <span className={s.radio} aria-hidden="true" />
          <span className={s.text}><b>plata by mono</b><small>{uah === undefined ? 'Pay in UAH' : `Pay in UAH: ₴${uah.toLocaleString('en-US', { minimumFractionDigits: 2 })}`}</small></span>
          <span className={s.monoLogo} aria-hidden="true">mono</span>
        </label>
        {method === 'mono' && (
          <p className={`${s.note} ${s.test}`}>
            <span className={s.tag}>Test mode</span>Use card <b>4242 4242 4242 4242</b> with any future date and any CVV.
          </p>
        )}
        <label className={s.opt}>
          <input type="radio" name="method" className={s.input} checked={method === 'card'} onChange={() => setMethod('card')} />
          <span className={s.radio} aria-hidden="true" />
          <span className={s.text}>
            <b>Saved card</b>
            <small>{!cards ? <Spinner /> : card ? `${card.brand === 'visa' ? 'Visa' : 'Mastercard'} **** ${card.last4}` : 'No saved card'}</small>
          </span>
          <span className={`${s.tag} ${s.demo}`}>Demo</span>
        </label>
        {method === 'card' && (
          <div className={s.cvv}>
            <p className={s.note}><span className={s.tag}>Demo</span>Simulation: no real charge. The order is paid instantly.</p>
            {card ? (
              <TextField
                value={cvv}
                onChange={setCvv}
                placeholder="Enter CVV"
                type="password"
                inputMode="numeric"
                autoComplete="cc-csc"
                name="cvv"
                error={error?.field === 'cvv' ? error.message : undefined}
                trailing={card.brand === 'visa' ? <Icon src="/visa_logo_icon.svg" size={54} label="Visa" /> : <span>Mastercard</span>}
              />
            ) : cards && <p className={s.note}><Link href="/profile/cards/new">Add a credit card</Link></p>}
          </div>
        )}
      </fieldset>

      {/* the promo screen applies the promo to this order (#246); the sheet closes, also when it already is that screen */}
      <Link href={`/promo?order=${order.id}`} className={s.promo} onClick={onClose}>
        <span className={promo ? undefined : s.placeholder}>{promo ? `${promo.shop} ${promo.title}` : 'Promocode'}</span>
        <span className={s.go}><Icon src="/arrow_icon.svg" size={14} /></span>
      </Link>

      <dl className={s.totals}>
        {q.goods > 0 && <div><dt>Goods:</dt><dd>{usd(q.goods)}</dd></div>}
        <div><dt>Amount:</dt><dd>{usd(q.amount)}</dd></div>
        {q.discount > 0 && <div><dt>Discount:</dt><dd>−{usd(q.discount)}</dd></div>}
        <div><dt>Taxes:</dt><dd>{usd(q.taxes)}</dd></div>
      </dl>

      <div ref={payRef} className={s.pay}>
        <Button type="submit" loading={busy} busyLabel="Paying…" disabled={method === 'card' && !card}>Pay {usd(q.total)}</Button>
        {method === 'mono' && <p className={s.fine}><Icon src="/icons/lock.svg" size={14} />You&apos;ll continue on the plata by mono page</p>}
      </div>
      {error && error.field !== 'cvv' && <p role="alert" className={s.error}>{error.message}</p>}
    </form>
  );
};
