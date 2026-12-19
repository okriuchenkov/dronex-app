'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';

import { ApiError, createOrder, getCart, quoteDelivery, removeLine, setLineQuantity, shortLines, useApi, type AddressSuggestion, type ShortLine } from '@/api';

import { AddressField } from '../AddressField/AddressField';
import { AnotherBuyer } from '../AnotherBuyer/AnotherBuyer';
import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';
import { categoryIcon, categoryName } from '../ParcelCard/ParcelCard';
import { Problem } from '../Problem/Problem';
import { Spinner } from '../Spinner/Spinner';
import { WaitingLine } from '../WaitingLine/WaitingLine';
import s from './CheckoutPage.module.css';

const money = (n: number) => `$${n.toFixed(2)}`;
const eta = (min: number) => (min < 60 ? `About ${min} min` : `About ${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`);
const items = (n: number) => `${n} item${n === 1 ? '' : 's'}`;

// Steps 2 and 3 of the order (step 1 is the cart): the address, then the price and Confirm. The shop and the goods come from the cart.
export const CheckoutPage = () => {
  const router = useRouter();
  const { data: cart, error: cartError, reload } = useApi(getCart, []);
  const [address, setAddress] = useState<AddressSuggestion>();
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<ApiError>();
  const [refused, setRefused] = useState<ShortLine[]>([]); // the lines the last Confirm was refused for, until each is fixed
  const [fixing, setFixing] = useState<string>(); // stockId of the line being set or removed
  const [fixFailed, setFixFailed] = useState(false);
  const placed = useRef(false); // the order is made: the cart is empty now and that is no reason to leave for it

  // One key per checkout: renewed only when the address changes, kept after a failed Confirm.
  // State (not useMemo, which React may recompute); set during render, React's pattern for state derived from props.
  const [checkout, setCheckout] = useState({ address, key: crypto.randomUUID() });
  if (checkout.address !== address) setCheckout({ address, key: crypto.randomUUID() });
  const idempotencyKey = checkout.key;

  useEffect(() => {
    if (cart && !cart.lines.length && !placed.current) router.replace('/cart');
  }, [cart, router]);

  const quote = useApi(
    () => (address && cart?.lines.length ? quoteDelivery({ address }) : Promise.resolve(undefined)),
    [address, cart?.lines.map((l) => [l.id, l.quantity])],
    false, // a quote depends on the address and the cart only: a realtime message must not disable Confirm under the user's finger
  );
  // Out of the zone: back to the address step, the typed text stays, the message sits under the field.
  const zoneError = [quote.error, createError].find((e) => e?.field === 'address')?.message;
  const step = !address || zoneError ? 2 : 3;

  async function confirm() {
    if (!address) return;
    setCreating(true);
    setCreateError(undefined);
    try {
      await createOrder({ address }, idempotencyKey);
      placed.current = true;
      router.push('/home');
    } catch (e) {
      const short = shortLines(e);
      if (short) {
        setRefused(short);
        reload(); // the cart shows what is left now
      } else setCreateError(e instanceof ApiError ? e : new ApiError(500, 'Something went wrong, try again'));
      setCreating(false);
    }
  }

  // "Set to N" / "Remove": the cart changes, the refusal loses that line and stays on this step.
  async function fix(short: ShortLine, remove: boolean) {
    const line = cart?.lines.find((l) => l.stockId === short.stockId);
    setFixing(short.stockId);
    setFixFailed(false);
    try {
      if (line) await (remove ? removeLine(line.id) : setLineQuantity(line.id, short.available));
      setRefused((r) => r.filter((x) => x.stockId !== short.stockId));
    } catch {
      setFixFailed(true);
    }
    setFixing(undefined);
  }

  const shop = cart?.shop;
  const shopCard = shop && (
    <div className={s.card}>
      <span className={s.disc} data-theme="dark"><Icon src={categoryIcon[shop.category as keyof typeof categoryIcon] ?? categoryIcon.clothes} size={26} /></span>
      <span className={s.grow}>
        <span className={s.name}>{shop.name}</span>
        <span className={s.sub}>{categoryName[shop.category as keyof typeof categoryName] ?? shop.category} · {shop.address}</span>
      </span>
      <Link href="/cart" className={s.change}>Edit cart</Link>
    </div>
  );
  const fine = cart?.lines.filter((l) => !refused.some((r) => r.stockId === l.stockId)) ?? [];

  return (
    <div className={s.page}>
      <AppHeader title="Delivery" back={step === 2 ? '/cart' : () => setAddress(undefined)} />
      <main className={s.main}>
        {cartError && !cart ? (
          <LoadError message="Couldn’t load your cart." onRetry={reload} />
        ) : !cart?.lines.length ? (
          <div aria-busy="true"><Spinner /></div>
        ) : (
          <>
            <p className={s.step}>Step {step} of 3 · {step === 2 ? 'Delivery address' : 'Check the price and flight time'}</p>
            {shopCard}

            {step === 2 && (
              <AddressField
                initial={address?.label ?? ''}
                error={zoneError}
                onSelect={(a) => { setCreateError(undefined); setAddress(a); }}
                onEdit={() => { setCreateError(undefined); setAddress(undefined); }}
              />
            )}

            {step === 3 && address && (
              <>
                <div className={s.card}>
                  <span className={s.disc} data-theme="dark"><Icon src="/icons/pin.svg" size={22} /></span>
                  <span className={s.grow}>
                    <span className={s.sub}>Deliver to</span>
                    <span className={s.name}>{address.label}</span>
                  </span>
                  <button type="button" className={s.change} aria-label="Change address" onClick={() => setAddress(undefined)}>Change</button>
                </div>

                {refused.length > 0 && (
                  <section className={s.refuse} aria-labelledby="refusal">
                    <div className={s.refuseHead}>
                      <Icon src="/icons/alert.svg" size={24} />
                      <div>
                        <b id="refusal">Some products are not available</b>
                        <span>Nothing was reserved and you were not charged. The rest of your cart is unchanged.</span>
                      </div>
                    </div>
                    {refused.map((r) => {
                      const line = cart.lines.find((l) => l.stockId === r.stockId);
                      return (
                        <div key={r.stockId} className={s.failed}>
                          <div className={s.failedHead}>
                            <span className={s.photo}>{line && <Image src={line.image} alt="" fill sizes="48px" />}</span>
                            <span className={s.grow}><b>{r.product}</b><small>{r.variant}</small></span>
                          </div>
                          <p className={s.asked}>You asked for {r.requested}. <b>{r.available ? `Only ${r.available} left.` : 'Out of stock.'}</b></p>
                          <div className={s.fixes}>
                            {r.available > 0 && (
                              <button type="button" className={`${s.fix} ${s.primary}`} disabled={!!fixing} onClick={() => fix(r, false)}>
                                {fixing === r.stockId ? 'Setting…' : `Set to ${r.available}`}
                              </button>
                            )}
                            <button type="button" className={s.fix} disabled={!!fixing} onClick={() => fix(r, true)}>Remove</button>
                          </div>
                        </div>
                      );
                    })}
                    {fixFailed && <p role="alert" className={s.fixError}>Couldn’t update the cart. Try again.</p>}
                    {fine.length > 0 && (
                      <p className={s.fine}>{fine.length} other line{fine.length === 1 ? ' is' : 's are'} fine: {fine.map((l) => `${l.product} · ${l.variant}`).join(', ')}.</p>
                    )}
                  </section>
                )}

                {quote.error ? <Problem title="Couldn’t calculate the price." onRetry={quote.reload} /> : (
                  <dl className={s.prices} aria-busy={!quote.data}>
                    <div><dt>Goods · {items(cart.lines.reduce((n, l) => n + l.quantity, 0))}</dt><dd>{quote.data ? money(quote.data.goods) : <i className={s.bar} />}</dd></div>
                    <div><dt>Delivery</dt><dd>{quote.data ? money(quote.data.amount) : <i className={s.bar} />}</dd></div>
                    <div><dt>Taxes</dt><dd>{quote.data ? money(quote.data.taxes) : <i className={s.bar} />}</dd></div>
                    <div className={s.total}><dt>Total</dt><dd>{quote.data ? money(quote.data.total) : <i className={s.bar} />}</dd></div>
                  </dl>
                )}
                {quote.data && (
                  <>
                    <p className={s.eta}><span>Flight time</span><b>{eta(quote.data.etaMinutes)}</b></p>
                    {quote.data.takeoffInMinutes > 0 && <WaitingLine minutes={quote.data.takeoffInMinutes} />}
                  </>
                )}
                <AnotherBuyer refused="Confirm" />
                {createError && <Problem title={createError.message} onRetry={confirm} />}
                <div className={s.foot}>
                  <Button onClick={confirm} loading={creating} busyLabel="Confirming…" disabled={!quote.data || quote.loading || refused.length > 0}>Confirm</Button>
                  <p className={s.note}>{refused.length ? 'Fix the lines above to continue.' : quote.error ? '' : !quote.data ? 'Calculating price…' : ''}</p>
                </div>
              </>
            )}
          </>
        )}
      </main>
    </div>
  );
};
