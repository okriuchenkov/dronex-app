'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { ApiError, createOrder, listShops, quoteDelivery, useApi, type AddressSuggestion, type Shop } from '@/api';

import { AddressField } from '../AddressField/AddressField';
import { AppHeader } from '../AppHeader/AppHeader';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import { WaitingLine } from '../WaitingLine/WaitingLine';
import s from './OrderDeliveryPage.module.css';
import { Problem } from './Problem';

const categoryIcon: Record<string, string> = {
  clothes: '/clothes_icon.svg',
  food: '/food_icon.svg',
  animals: '/animals_icon.svg',
  medicine: '/medicine_icon.svg',
  electronics: '/electronic_icon.svg',
};
const categoryName: Record<string, string> = { clothes: 'Clothes', food: 'Bakery', animals: 'Pet store', medicine: 'Pharmacy', electronics: 'Electronics' };

const money = (n: number) => `$${n.toFixed(2)}`;
const eta = (min: number) => (min < 60 ? `About ${min} min` : `About ${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`);

const ShopSummary = ({ shop, onChange }: { shop: Shop; onChange: () => void }) => (
  <div className={s.card}>
    <span className={s.disc} data-theme="dark"><Icon src={categoryIcon[shop.category] ?? '/clothes_icon.svg'} size={26} /></span>
    <span className={s.grow}>
      <span className={s.name}>{shop.name}</span>
      <span className={s.sub}>{categoryName[shop.category] ?? shop.category} · {shop.address}</span>
    </span>
    <button type="button" className={s.change} aria-label="Change store" onClick={onChange}>Change</button>
  </div>
);

export const OrderDeliveryPage = () => {
  const router = useRouter();
  const [shop, setShop] = useState<Shop>();
  const [address, setAddress] = useState<AddressSuggestion>();
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<ApiError>();

  // One key per checkout: renewed only when the shop or the address changes, kept after a failed Confirm.
  // State (not useMemo, which React may recompute); set during render, React's pattern for state derived from props.
  const [checkout, setCheckout] = useState({ shopId: shop?.id, address, key: crypto.randomUUID() });
  if (checkout.shopId !== shop?.id || checkout.address !== address) {
    setCheckout({ shopId: shop?.id, address, key: crypto.randomUUID() });
  }
  const idempotencyKey = checkout.key;

  const shops = useApi(listShops, []);
  const quote = useApi(
    () => (shop && address ? quoteDelivery({ shopId: shop.id, address }) : Promise.resolve(undefined)),
    [shop?.id, address],
    false, // a quote depends on the shop and address only: a realtime message must not disable Confirm under the user's finger
  );
  // Out of the zone: back to the address step, the typed text stays, the message sits under the field.
  const zoneError = [quote.error, createError].find((e) => e?.field === 'address')?.message;
  const step = !shop ? 1 : !address || zoneError ? 2 : 3;

  async function confirm() {
    if (!shop || !address) return;
    setCreating(true);
    setCreateError(undefined);
    try {
      await createOrder({ shopId: shop.id, address }, idempotencyKey);
      router.push('/home');
    } catch (e) {
      setCreateError(e instanceof ApiError ? e : new ApiError(500, 'Something went wrong, try again'));
      setCreating(false);
    }
  }

  const back = step === 1 ? '/home' : step === 2 ? () => setShop(undefined) : () => setAddress(undefined);
  const titles = ['Choose a store', 'Delivery address', 'Order summary'];
  const intro = ['Where should we pick up your order?', 'Where should we deliver?', 'Check your order'];

  return (
    <div className={s.page}>
      <AppHeader title={titles[step - 1]} back={back} />
      <main className={s.main}>
        {step === 2 && shop && <ShopSummary shop={shop} onChange={() => setShop(undefined)} />}
        {step !== 2 && <p className={s.step}>Step {step} of 3 · {intro[step - 1]}</p>}
        {step === 2 && <p className={s.step}>Step 2 of 3 · {intro[1]}</p>}

        {step === 1 && (
          shops.error ? <Problem title="Couldn't load stores" onRetry={shops.reload} /> :
          !shops.data ? <div aria-busy="true"><Spinner /></div> : (
            <ul className={s.list}>
              {shops.data.map((sh) => (
                <li key={sh.id}>
                  <button type="button" className={`${s.card} ${s.row}`} onClick={() => setShop(sh)}>
                    <span className={s.disc} data-theme="dark"><Icon src={categoryIcon[sh.category] ?? '/clothes_icon.svg'} size={26} /></span>
                    <span className={s.grow}>
                      <span className={s.name}>{sh.name}</span>
                      <span className={s.sub}>{categoryName[sh.category] ?? sh.category} · {sh.address}</span>
                    </span>
                    <span className={s.chevron}><Icon src="/arrow_back.svg" size={14} /></span>
                  </button>
                </li>
              ))}
            </ul>
          )
        )}

        {step === 2 && (
          <AddressField
            key={shop?.id}
            initial={address?.label ?? ''}
            error={zoneError}
            onSelect={(a) => { setCreateError(undefined); setAddress(a); }}
            onEdit={() => { setCreateError(undefined); setAddress(undefined); }}
          />
        )}

        {step === 3 && shop && address && (
          <>
            <ShopSummary shop={shop} onChange={() => setShop(undefined)} />
            <div className={s.card}>
              <span className={s.disc} data-theme="dark"><Icon src="/icons/pin.svg" size={22} /></span>
              <span className={s.grow}>
                <span className={s.sub}>Deliver to</span>
                <span className={s.name}>{address.label}</span>
              </span>
              <button type="button" className={s.change} aria-label="Change address" onClick={() => setAddress(undefined)}>Change</button>
            </div>
            {quote.error ? <Problem title="Couldn't calculate the price" onRetry={quote.reload} /> : (
              <dl className={s.prices} aria-busy={!quote.data}>
                <div><dt>Delivery</dt><dd>{quote.data ? money(quote.data.amount) : <i className={s.bar} />}</dd></div>
                <div><dt>Taxes</dt><dd>{quote.data ? money(quote.data.taxes) : <i className={s.bar} />}</dd></div>
                <div className={s.total}><dt>Total</dt><dd>{quote.data ? money(quote.data.total) : <i className={s.bar} />}</dd></div>
              </dl>
            )}
            {quote.data && (
              <div className={`${s.card} ${s.col}`}>
                <div className={s.top}>
                  <span className={s.disc} data-theme="dark"><Icon src="/icons/drone.svg" size={24} /></span>
                  <span className={s.grow}>
                    <span className={s.name}>{eta(quote.data.etaMinutes)}</span>
                    <span className={s.sub}>Estimated flight time</span>
                  </span>
                </div>
                {quote.data.takeoffInMinutes > 0 && <WaitingLine minutes={quote.data.takeoffInMinutes} inCard />}
              </div>
            )}
            {createError && <Problem title={createError.message} onRetry={confirm} />}
            <Button onClick={confirm} loading={creating} disabled={!quote.data || quote.loading}>Confirm</Button>
            <p className={s.note}>{quote.data ? "You'll pay for the delivery on the next step." : quote.error ? '' : 'Calculating price…'}</p>
          </>
        )}
      </main>
    </div>
  );
};
