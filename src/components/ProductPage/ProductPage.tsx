'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useState } from 'react';

import { addToCart, getCart, getProduct, otherShop, useApi, type Offer, type ProductDetail, type ShopRef, type Variant } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { CartButton } from '../CartButton/CartButton';
import { ConfirmDialog } from '../ConfirmDialog/ConfirmDialog';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';
import { QuantityStepper } from '../QuantityStepper/QuantityStepper';
import { Spinner } from '../Spinner/Spinner';

import s from './ProductPage.module.css';

const MAX = 10; // a line holds 1 to 10 (backend cart.MAX_QUANTITY)
const usd = (n: number) => `$${n.toFixed(2)}`;
const left = (v: Variant) => v.offers.reduce((n, o) => n + o.available, 0);

// The variant of the chosen option values; a value that no variant has with the other choices falls back to the first variant that has it.
function pick(p: ProductDetail, values: Record<string, string>, option?: string, value?: string): Variant {
  const next = option ? { ...values, [option]: value! } : values;
  const same = (v: Variant, keys: string[]) => keys.every((k) => v.values[k] === next[k]);
  return p.variants.find((v) => same(v, p.options)) ?? p.variants.find((v) => same(v, option ? [option] : [])) ?? p.variants[0];
}

const Chips = ({ p, variant, onPick }: { p: ProductDetail; variant: Variant; onPick: (option: string, value: string) => void }) => (
  <>
    {p.options.map((option) => {
      const values = [...new Set(p.variants.map((v) => v.values[option]))];
      return (
        <fieldset key={option} className={s.options}>
          <legend className={s.legend}>{option}</legend>
          <div className={s.chips}>
            {values.map((value) => {
              // out of stock everywhere (with the other choices kept): struck through, but it can still be chosen to see the rows
              const out = left(pick(p, variant.values, option, value)) === 0;
              return (
                <label key={value} className={`${s.chip} ${out ? s.out : ''}`}>
                  <input type="radio" name={option} className={s.input} checked={variant.values[option] === value} onChange={() => onPick(option, value)} />
                  <span>{value}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
      );
    })}
  </>
);

const ShopRow = ({ offer, selected, onPick }: { offer: Offer; selected: boolean; onPick: () => void }) => {
  const none = offer.available === 0;
  return (
    <label className={`${s.shop} ${selected ? s.sel : ''} ${none ? s.none : ''}`}>
      <input type="radio" name="shop" className={s.input} checked={selected} disabled={none} onChange={onPick} />
      <span className={s.radio} aria-hidden="true" />
      <span className={s.grow}>
        <b>{offer.shop.name}</b>
        <small>{offer.shop.address}</small>
        {offer.flightMinutes != null && <small className={s.fly}><Icon src="/icons/drone.svg" size={16} />{offer.flightMinutes} min flight</small>}
      </span>
      <span className={s.price}>
        <b>{usd(offer.price)}</b>
        <small className={offer.available <= 2 ? s.low : undefined}>{none ? 'Out of stock' : `${offer.available} left`}</small>
      </span>
    </label>
  );
};

export const ProductPage = ({ id }: { id: string }) => {
  const { data: product, error, reload } = useApi(() => getProduct(id), [id]);
  const { data: cart } = useApi(getCart, []);
  const [values, setValues] = useState<Record<string, string>>();
  const [stockId, setStockId] = useState<string>();
  const [quantity, setQuantity] = useState(1);
  const [busy, setBusy] = useState(false);
  const [added, setAdded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [replacing, setReplacing] = useState<ShopRef>();

  const variant = product && pick(product, values ?? product.variants.find((v) => left(v) > 0)?.values ?? {});
  const offer = variant && (variant.offers.find((o) => o.stockId === stockId && o.available > 0) ?? variant.offers.find((o) => o.available > 0));
  const items = cart?.lines.reduce((n, l) => n + l.quantity, 0) ?? 0;
  const qty = offer ? Math.min(quantity, offer.available, MAX) : 1;

  async function add(replace = false) {
    if (!offer) return;
    setBusy(true);
    setFailed(false);
    setAdded(false);
    try {
      await addToCart(offer.stockId, qty, replace);
      setReplacing(undefined);
      setAdded(true);
    } catch (e) {
      const shop = otherShop(e);
      if (shop && !replace) setReplacing(shop);
      else setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={s.page}>
      <AppHeader title="Product" back="/catalog" end={<CartButton />} />
      <main className={s.main}>
        {error && !product ? (
          <LoadError message="Couldn’t load the product." onRetry={reload} />
        ) : !product || !variant ? (
          <div className={s.center}><Spinner /></div>
        ) : (
          <>
            <div className={s.hero}><Image src={product.image} alt="" fill sizes="351px" priority /></div>
            <h2 className={s.name}>{product.name}</h2>
            <p className={s.description}>{product.description}</p>
            <Chips p={product} variant={variant} onPick={(option, value) => { setValues(pick(product, variant.values, option, value).values); setAdded(false); }} />
            <h3 className={s.where}>Where to buy</h3>
            {variant.offers.map((o) => (
              <ShopRow key={o.stockId} offer={o} selected={o.stockId === offer?.stockId} onPick={() => { setStockId(o.stockId); setAdded(false); }} />
            ))}
          </>
        )}
      </main>
      {product && (
        <div className={s.bar}>
          <div role="status" className={s.status}>
            {added && (
              <div className={s.toast}>
                <Icon src="/icons/check-circle.svg" size={22} />
                <span>Added to cart</span>
                <Link href="/cart" className={s.open}>Open cart</Link>
              </div>
            )}
          </div>
          {failed && <p role="alert" className={s.error}><Icon src="/icons/alert.svg" size={20} />Couldn’t add to the cart. Try again.</p>}
          <div className={s.row}>
            <QuantityStepper value={qty} min={1} max={offer ? Math.min(offer.available, MAX) : 1} disabled={!offer || busy} onChange={setQuantity} />
            <Button disabled={!offer} loading={busy} busyLabel="Adding…" onClick={() => add()}>{offer ? 'Add to cart' : 'Out of stock'}</Button>
          </div>
        </div>
      )}
      <ConfirmDialog
        open={!!replacing}
        title={`Replace the cart from ${replacing?.name}?`}
        text={`A cart holds products of one shop. Adding this product removes the ${items} item${items === 1 ? '' : 's'} from ${replacing?.name}.`}
        confirm="Replace cart"
        keep="Keep my cart"
        busy={busy}
        onConfirm={() => add(true)}
        onClose={() => setReplacing(undefined)}
      />
    </div>
  );
};
