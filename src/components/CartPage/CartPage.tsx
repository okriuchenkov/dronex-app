'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { getCart, removeLine, setLineQuantity, useApi, type Cart, type CartLine } from '@/api';

import { AnotherBuyer } from '../AnotherBuyer/AnotherBuyer';
import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';
import { categoryIcon, categoryName } from '../ParcelCard/ParcelCard';
import { QuantityStepper } from '../QuantityStepper/QuantityStepper';
import { Spinner } from '../Spinner/Spinner';

import s from './CartPage.module.css';

const MAX = 10; // a line holds 1 to 10 (backend cart.MAX_QUANTITY)
const usd = (n: number) => `$${n.toFixed(2)}`;
const items = (n: number) => `${n} item${n === 1 ? '' : 's'}`;

const problem = (l: CartLine) => (l.available === 0 ? 'Out of stock' : l.quantity > l.available ? `Only ${l.available} left` : undefined);

export const CartPage = () => {
  const router = useRouter();
  const { data: loaded, error, reload } = useApi(getCart, []);
  // The answer of the last change shows at once, until the refetch it triggers replaces `loaded` (else a quick second tap works on stale numbers).
  const [fresh, setFresh] = useState<{ base?: Cart; cart: Cart }>();
  const cart = fresh && fresh.base === loaded ? fresh.cart : loaded;
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  // one change at a time: the cart refetches after each (invalidate), so the screen never shows a half-applied state
  async function change(job: Promise<Cart>) {
    setBusy(true);
    setFailed(false);
    try {
      setFresh({ base: loaded, cart: await job });
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={s.page}>
      <AppHeader title="Cart" back="/catalog" end={<span className={s.spacer} />} />
      <main className={s.main}>
        {error && !cart ? (
          <LoadError message="Couldn’t load your cart." onRetry={reload} />
        ) : !cart ? (
          <div className={s.center}><Spinner /></div>
        ) : !cart.lines.length ? (
          <>
            <EmptyState title="Your cart is empty" text="Find a product in the catalog and add it here." />
            <Link href="/catalog" className={s.cta}>Open the catalog</Link>
          </>
        ) : (
          <>
            {cart.shop && (
              <div className={s.shop}>
                <span className={s.disc} data-theme="dark"><Icon src={categoryIcon[cart.shop.category as keyof typeof categoryIcon] ?? categoryIcon.clothes} size={26} /></span>
                <span className={s.shopText}><b>{cart.shop.name}</b><small>{categoryName[cart.shop.category as keyof typeof categoryName] ?? cart.shop.category} · {cart.shop.address}</small></span>
              </div>
            )}
            <ul className={s.lines}>
              {cart.lines.map((l) => {
                const why = problem(l);
                return (
                  <li key={l.id} className={`${s.line} ${why ? s.bad : ''}`}>
                    <span className={s.photo}><Image src={l.image} alt="" fill sizes="64px" /></span>
                    <div className={s.info}>
                      <b>{l.product}</b>
                      <small>{l.variant}</small>
                      <small>{usd(l.unitPrice)} each</small>
                      {why && <p className={s.warn}><Icon src="/icons/alert.svg" size={20} />{why}</p>}
                      <div className={s.row}>
                        <QuantityStepper value={l.quantity} min={1} max={MAX} disabled={busy} onChange={(q) => change(setLineQuantity(l.id, q))} />
                        <span className={s.total}>{usd(l.unitPrice * l.quantity)}</span>
                      </div>
                    </div>
                    <button type="button" className={s.remove} aria-label={`Remove ${l.product}`} disabled={busy} onClick={() => change(removeLine(l.id))}>
                      <Icon src="/icons/trash.svg" size={20} />
                    </button>
                  </li>
                );
              })}
            </ul>
            {failed && <p role="alert" className={s.error}>Couldn’t update the cart. Try again.</p>}
            <div className={s.goods}>
              <b>Goods · {items(cart.lines.reduce((n, l) => n + l.quantity, 0))}</b>
              <b className={s.sum}>{usd(cart.goodsTotal)}</b>
            </div>
            <AnotherBuyer line={`${cart.lines[0].product} · ${cart.lines[0].variant}`} refused="checkout" />
            <div className={s.foot}>
              <Button onClick={() => router.push('/checkout')} disabled={!cart.fits}>Checkout</Button>
              {!cart.fits && <p className={s.reason}>Checkout is available when every line is in stock. Change the quantity or remove the line.</p>}
            </div>
          </>
        )}
      </main>
    </div>
  );
};
