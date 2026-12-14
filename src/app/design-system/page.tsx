'use client';

import { useState } from 'react';

import { Avatar } from '@/components/Avatar/Avatar';
import { BankCard } from '@/components/BankCard/BankCard';
import { BottomSheet } from '@/components/BottomSheet/BottomSheet';
import { Button } from '@/components/Button/Button';
import { EmptyState } from '@/components/EmptyState/EmptyState';
import { Icon } from '@/components/Icon/Icon';
import { ParcelCard } from '@/components/ParcelCard/ParcelCard';
import { Section } from '@/components/Section/Section';
import { Spinner } from '@/components/Spinner/Spinner';
import { Switch } from '@/components/Switch/Switch';
import { TextField } from '@/components/TextField/TextField';
import styles from './page.module.css';

const colors = [
  'accent', 'accent-pressed', 'on-accent', 'bg', 'surface', 'surface-2',
  'text', 'text-secondary', 'link', 'border', 'success', 'chip', 'overlay',
];

const icons = ['tab-home', 'tab-promo', 'tab-profile', 'ticket', 'user', 'step-accepted', 'step-sent', 'step-arriving', 'step-delivered'];
const noop = () => {};

export default function DesignSystem() {
  const [sheet, setSheet] = useState(false);
  const [on, setOn] = useState(false);
  const [text, setText] = useState('');
  return (
    <main className={styles.page}>
      <h1 className={styles.h1}>Design system</h1>
      <h2 className={styles.h2}>Colors</h2>
      <ul className={styles.swatches}>
        {colors.map((c) => (
          <li key={c} className={styles.swatch}>
            <span className={styles.chip} style={{ background: `var(--color-${c})` }} />
            --color-{c}
          </li>
        ))}
      </ul>
      <h2 className={styles.h2}>Typography</h2>
      <h1 className={styles.h1}>Heading 1 — Kallisto</h1>
      <h2 className={styles.h2}>Heading 2 — Kallisto</h2>
      <p>Body — Inter. Delivering your mail with the power of flight.</p>
      <p className={styles.caption}>Caption — secondary text</p>
      <h2 className={styles.h2}>Radii</h2>
      <div className={styles.radii}>
        {['s', 'm', 'l', 'pill'].map((r) => (
          <span key={r} className={styles.radius} style={{ borderRadius: `var(--radius-${r})` }}>{r}</span>
        ))}
      </div>
      <h2 className={styles.h2}>Buttons</h2>
      <div className={styles.stack}>
        <Button>Pay $24.84</Button>
        <Button variant="ghost">Ghost</Button>
        <Button disabled>Disabled</Button>
        <Button loading>Loading</Button>
        <Spinner />
        <Button variant="ghost" onClick={() => setSheet(true)}>Open sheet</Button>
      </div>
      <h2 className={styles.h2}>Icons</h2>
      <div className={styles.radii}>
        {icons.map((i) => <Icon key={i} src={`/icons/${i}.svg`} label={i} />)}
      </div>
      <h2 className={styles.h2}>Fields</h2>
      <div className={styles.stack}>
        <TextField value={text} onChange={setText} placeholder="Name" />
        <TextField value="12" onChange={noop} placeholder="Enter CVV" error="Enter 3 or 4 digits" inputMode="numeric" />
        <Switch checked={on} onChange={setOn} label="Dark theme" />
        <Avatar src="/avatar.png" />
      </div>
      <div className={styles.panel}>
        <Section title="Tracking history" action={{ label: 'Show all', href: '/history' }}>
          <ParcelCard category="clothes" shop="American Eagle" trackingNumber="FD554385773PW" meta="06/06/2023" metaKind="date" action="pay" onAction={noop} />
          <ParcelCard category="food" shop="Colson Patisserie" trackingNumber="GF838777484HH" meta="3:43 PM" metaKind="time" action="track" onAction={noop} />
          <ParcelCard category="medicine" shop="Meds Pharmacy" trackingNumber="YY5433748333RF" meta="06/06/2023" metaKind="date" action="details" onAction={noop} />
        </Section>
        <EmptyState title="Nothing found" text="Check the tracking number" />
      </div>
      <h2 className={styles.h2}>Bank cards</h2>
      <div className={styles.stack}>
        <BankCard brand="visa" last4="0055" holder="Julia Mayer" exp="**/**" tone="accent" />
        <BankCard brand="mastercard" last4="8668" holder="Julia Mayer" exp="**/**" />
      </div>
      <BottomSheet open={sheet} onClose={() => setSheet(false)} title="Payment">
        <Button onClick={() => setSheet(false)}>Pay $24.84</Button>
      </BottomSheet>
    </main>
  );
}
