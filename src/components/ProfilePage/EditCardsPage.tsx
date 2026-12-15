'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { listCards, saveCardChanges, useApi, type Card } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { BankCard } from '../BankCard/BankCard';
import { BottomSheet } from '../BottomSheet/BottomSheet';
import { Button } from '../Button/Button';
import { Icon } from '../Icon/Icon';
import { Spinner } from '../Spinner/Spinner';
import { LoadError } from '../LoadError/LoadError';

import s from './Profile.module.css';

const brandName = { visa: 'Visa', mastercard: 'Mastercard' };

// 33-edit-cards: default card and removals (after confirmation) are only marked here and applied on "Save changes".
export const EditCardsPage = () => {
  const router = useRouter();
  const { data, error: loadError, reload } = useApi(listCards, []);
  const cards = data ?? [];
  const [picked, setPicked] = useState<string>();
  const [removing, setRemoving] = useState<Card>();
  const [removed, setRemoved] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const kept = cards.filter((c) => !removed.includes(c.id));
  const selected = kept.find((c) => c.id === picked) ?? kept.find((c) => c.isDefault) ?? kept[0];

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

  const confirmRemove = () => {
    setRemoved((r) => [...r, removing!.id]);
    setRemoving(undefined);
  };

  const save = async () => {
    const ok = await run(() => saveCardChanges(removed, selected && !selected.isDefault ? selected.id : undefined), 'Could not save changes');
    if (ok) router.push('/profile');
  };

  return (
    <div className={s.page}>
      <AppHeader title="Edit Credit cards" />
      <main className={`${s.body} ${s.screen}`}>
        <h2 className={s.h2}>Credit cards</h2>
        {selected && <BankCard brand={selected.brand} last4={selected.last4} holder={selected.holder} exp={selected.exp} tone="accent" />}
        {!data && (loadError ? <LoadError what="cards" onRetry={reload} /> : <Spinner />)}
        {data?.length === 0 && (
          <Link href="/profile/cards/new" className={s.addRow}>
            <span className={s.plus} aria-hidden="true">+</span>Add credit card
          </Link>
        )}
        <ul className={s.rows}>
          {cards.map((c) => (
            <li key={c.id} className={`${s.row} ${removed.includes(c.id) ? s.marked : ''}`}>
              <label className={s.pick}>
                {c.brand === 'visa' ? <Icon src="/visa_logo_icon.svg" size={44} /> : <Image src="/mastercard_logo.svg" width={40} height={24} alt="" />}
                <span>
                  {brandName[c.brand]}
                  <span className={`${s.muted} ${s.last4}`}>**** {c.last4}</span>
                  {removed.includes(c.id) && <span className={s.muted}>Will be removed on save</span>}
                </span>
                <input
                  type="radio"
                  name="default-card"
                  className={s.radio}
                  checked={selected?.id === c.id}
                  disabled={removed.includes(c.id)}
                  onChange={() => setPicked(c.id)}
                />
              </label>
              {removed.includes(c.id) ? (
                <button
                  type="button"
                  className={s.undo}
                  aria-label={`Keep card ending ${c.last4}`}
                  onClick={() => setRemoved((r) => r.filter((id) => id !== c.id))}
                >
                  Undo
                </button>
              ) : (
                <button type="button" className={s.remove} aria-label={`Remove card ending ${c.last4}`} onClick={() => setRemoving(c)}>
                  <Icon src="/close_menu_icon.svg" size={16} />
                </button>
              )}
            </li>
          ))}
        </ul>
        {error && <p role="alert" className={s.alert}>{error}</p>}
        <div className={s.submit}>
          <Button loading={busy} onClick={save}>Save changes</Button>
        </div>
      </main>
      <BottomSheet open={!!removing} onClose={() => setRemoving(undefined)} title="Remove card?">
        <p className={s.confirm}>The card **** {removing?.last4} will be removed from your profile after you save.</p>
        <div className={s.actions}>
          <Button onClick={confirmRemove}>Remove</Button>
          <Button variant="ghost" onClick={() => setRemoving(undefined)}>Cancel</Button>
        </div>
      </BottomSheet>
    </div>
  );
};
