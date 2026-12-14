'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { listCards, removeCard, setDefaultCard, useApi, type Card } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { BankCard } from '../BankCard/BankCard';
import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';

import s from './Profile.module.css';

const brandName = { visa: 'Visa', mastercard: 'Mastercard' };

// 33-edit-cards: pick the default card (applied on "Save changes"), remove a card (immediately, after confirmation).
export const EditCardsPage = () => {
  const router = useRouter();
  const { data: cards = [] } = useApi(listCards, []);
  const [picked, setPicked] = useState<string>();
  const [removing, setRemoving] = useState<Card>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const selected = cards.find((c) => c.id === picked) ?? cards.find((c) => c.isDefault);

  const run = async (action: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setError(undefined);
    try {
      await action();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : fallback);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const confirmRemove = async () => {
    const card = removing!;
    setRemoving(undefined);
    await run(() => removeCard(card.id), 'Could not remove the card');
  };

  const save = async () => {
    const ok = !selected || selected.isDefault || (await run(() => setDefaultCard(selected.id), 'Could not save changes'));
    if (ok) router.push('/profile');
  };

  return (
    <div className={s.page}>
      <AppHeader title="Edit Credit cards" />
      <main className={`${s.body} ${s.screen}`}>
        <h2 className={s.h2}>Credit cards</h2>
        {selected && <BankCard brand={selected.brand} last4={selected.last4} holder={selected.holder} exp={selected.exp} tone="accent" />}
        {cards.length === 0 && (
          <Link href="/profile/cards/new" className={s.addRow}>
            <span className={s.plus} aria-hidden="true">+</span>Add credit card
          </Link>
        )}
        <ul className={s.rows}>
          {cards.map((c) => (
            <li key={c.id} className={s.row}>
              <label className={s.pick}>
                {c.brand === 'visa' ? <Icon src="/visa_logo_icon.svg" size={44} /> : <span className={s.brand}>MC</span>}
                <span>
                  {brandName[c.brand]}
                  <span className={s.muted}>**** {c.last4}</span>
                </span>
                <input type="radio" name="default-card" className={s.radio} checked={selected?.id === c.id} onChange={() => setPicked(c.id)} />
              </label>
              <button type="button" className={s.remove} aria-label={`Remove card ending ${c.last4}`} onClick={() => setRemoving(c)}>
                <Icon src="/close_menu_icon.svg" size={16} />
              </button>
            </li>
          ))}
        </ul>
        {error && <p role="alert" className={s.alert}>{error}</p>}
        <div className={s.submit}>
          <Button loading={busy} onClick={save}>Save changes</Button>
        </div>
      </main>
      <BottomSheet open={!!removing} onClose={() => setRemoving(undefined)} title="Remove card?">
        <p className={s.confirm}>The card **** {removing?.last4} will be removed from your profile.</p>
        <div className={s.actions}>
          <Button onClick={confirmRemove}>Remove</Button>
          <Button variant="ghost" onClick={() => setRemoving(undefined)}>Cancel</Button>
        </div>
      </BottomSheet>
    </div>
  );
};
