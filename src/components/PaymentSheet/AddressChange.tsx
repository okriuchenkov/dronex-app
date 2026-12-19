import { useState } from 'react';

import { ApiError, changeAddress, quote, quoteDelivery, useApi, type AddressSuggestion, type Order } from '@/api';

import { AddressField } from '../AddressField/AddressField';
import { Button } from '../Button/Button';
import { Spinner } from '../Spinner/Spinner';
import { WaitingLine } from '../WaitingLine/WaitingLine';

import s from './PaymentSheet.module.css';

const usd = (n: number) => `$${n.toFixed(2)}`;

interface Props {
  order: Order;
  busy: boolean;
  setBusy: (b: boolean) => void;
  onSaved: (o: Order) => void;
  onChanged: () => void; // 409 order_changed: back to the payment view, which shows the banner
  onKeep: () => void;
}

// "Change" in the payment sheet: pick an address, see the server's price for it next to the current one, save.
export const AddressChange = ({ order, busy, setBusy, onSaved, onChanged, onKeep }: Props) => {
  const [picked, setPicked] = useState<AddressSuggestion>();
  const [error, setError] = useState<ApiError>();
  const next = useApi(() => (picked ? quoteDelivery({ shopId: order.shopId, address: picked }) : Promise.resolve(undefined)), [picked]);
  const zoneError = [next.error, error].find((e) => e?.field === 'address')?.message;
  const otherError = [next.error, error].find((e) => e && e.field !== 'address')?.message; // quote failed (network, 5xx) or save refused

  async function save() {
    if (!picked || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      onSaved(await changeAddress(order.id, picked, order.version));
    } catch (e) {
      if (e instanceof ApiError && e.code === 'order_changed') onChanged();
      else setError(e instanceof ApiError ? e : new ApiError(500, 'Something went wrong, try again'));
    }
    setBusy(false);
  }

  const price = next.data;
  const old = quote(order); // its shop's delivery quote below has no goods: they stay the same, so both totals add them
  const min = (m: number) => `${m} min`;

  return (
    <div className={s.form}>
      <AddressField
        initial=""
        error={zoneError}
        disabled={busy}
        onSelect={(a) => { setError(undefined); setPicked(a); }}
        onEdit={() => { setError(undefined); setPicked(undefined); }}
      />
      {picked && !zoneError && (price ? (
        <>
          <dl className={s.cmp}>
            <div className={s.head}><span /><span>Now</span><span>New</span></div>
            {old.goods > 0 && <div><dt>Goods</dt><dd>{usd(old.goods)}</dd><dd>{usd(old.goods)}</dd></div>}
            <div><dt>Delivery</dt><dd>{usd(old.amount)}</dd><dd>{usd(price.amount)}</dd></div>
            <div><dt>Taxes</dt><dd>{usd(old.taxes)}</dd><dd>{usd(price.taxes)}</dd></div>
            <div><dt>Flight time</dt><dd>{min(order.etaMinutes)}</dd><dd>{min(price.etaMinutes)}</dd></div>
            <div><dt>Total</dt><dd>{usd(old.total)}</dd><dd>{usd((Math.round(old.goods * 100) + Math.round(price.total * 100)) / 100)}</dd></div>
          </dl>
          {price.takeoffInMinutes > 0 && <WaitingLine minutes={price.takeoffInMinutes} />}
        </>
      ) : next.loading ? <Spinner /> : null)}
      {otherError && <p role="alert" className={s.error}>{otherError}</p>}
      <div className={s.actions}>
        <Button onClick={save} loading={busy} busyLabel="Saving…" disabled={!price || !!zoneError}>Save address</Button>
        <button type="button" className={s.link} onClick={onKeep} disabled={busy}>Keep current address</button>
      </div>
    </div>
  );
};
