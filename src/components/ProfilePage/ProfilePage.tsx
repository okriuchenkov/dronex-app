'use client';

import Link from 'next/link';

import { getMe, listCards, useApi } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { BankCard } from '../BankCard/BankCard';
import { Icon } from '../Icon/Icon';
import { TabBar } from '../TabBar/TabBar';
import { AddCardSheet } from './AddCardSheet';

import s from './Profile.module.css';

// A failed load says so (a 401 leads to /sign anyway) instead of an empty screen.
export const LoadError = ({ what, onRetry }: { what: 'profile' | 'cards'; onRetry: () => void }) => (
  <div className={s.head}>
    <p role="alert" className={s.alert}>Couldn’t load your {what}.</p>
    <button type="button" className={s.edit} onClick={onRetry}>Try again</button>
  </div>
);

// `/profile` and `/profile/cards/new` (same screen with the add-card sheet on top, as in 35-add-card).
export const ProfilePage = ({ addCard = false }: { addCard?: boolean }) => {
  const { data: me, error: meError, reload: reloadMe } = useApi(getMe, []);
  const { data: cards, error: cardsError, reload: reloadCards } = useApi(listCards, []);

  return (
    <div className={s.page}>
      <AppHeader title="Profile" />
      <main className={`${s.body} ${s.withTabs}`}>
        <section className={s.section}>
          <div className={s.head}>
            <h2 className={s.h2}>Personal information</h2>
            <Link href="/profile/edit" className={s.edit} aria-label="Edit personal information">Edit</Link>
          </div>
          {!me && meError && <LoadError what="profile" onRetry={reloadMe} />}
          <dl className={s.info}>
            <dt>Name</dt><dd>{me?.name}</dd>
            <dt>E-mail:</dt><dd>{me?.email}</dd>
          </dl>
          {/* ponytail: social links are display-only until real OAuth (M2+) */}
          <ul className={s.socials}>
            <li className={s.social}>
              <Icon src="/facebook.svg" size={32} />
              <p>Facebook<span className={s.connected}>Connected</span></p>
            </li>
            <li className={s.social}>
              <Icon src="/google.svg" size={32} />
              <p>Google<span>Disconnected</span></p>
            </li>
          </ul>
        </section>

        <section className={s.section}>
          <div className={s.head}>
            <h2 className={s.h2}>Credit cards</h2>
            {!!cards?.length && <Link href="/profile/cards" className={s.edit} aria-label="Edit credit cards">Edit</Link>}
          </div>
          {!cards && cardsError && <LoadError what="cards" onRetry={reloadCards} />}
          {cards && cards.length === 0 && (
            <Link href="/profile/cards/new" className={s.addRow}>
              <span className={s.plus} aria-hidden="true">+</span>Add credit card
            </Link>
          )}
          {!!cards?.length && (
            <div className={s.cards}>
              <Link href="/profile/cards/new" className={`${s.plus} ${s.corner}`} aria-label="Add credit card">+</Link>
              {cards.map((c) => (
                <BankCard key={c.id} brand={c.brand} last4={c.last4} holder={c.holder} exp={c.exp} tone={c.isDefault ? 'accent' : 'surface'} />
              ))}
            </div>
          )}
        </section>
      </main>
      <TabBar active="profile" />
      {addCard && <AddCardSheet />}
    </div>
  );
};
