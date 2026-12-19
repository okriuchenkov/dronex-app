import Image from 'next/image';
import type { ReactNode } from 'react';

import { Icon } from '../Icon/Icon';
import s from './ParcelCard.module.css';

export const categoryIcon = {
  clothes: '/clothes_icon.svg',
  food: '/food_icon.svg',
  animals: '/animals_icon.svg',
  medicine: '/medicine_icon.svg',
  electronics: '/electronic_icon.svg',
};

export const categoryName = { clothes: 'Clothes', food: 'Bakery', animals: 'Pet store', medicine: 'Pharmacy', electronics: 'Electronics' };

const actionIcon = {
  pay: { src: '/dollar_icon.svg', label: 'Pay' },
  track: { src: '/arrow_icon.svg', label: 'Track' },
  details: { src: '/details_icon.svg', label: 'Details' },
};

interface ParcelCardProps {
  category: keyof typeof categoryIcon;
  shop: string;
  trackingNumber: string;
  meta: string;
  metaKind: 'date' | 'time';
  action: keyof typeof actionIcon;
  onAction: () => void;
  disabled?: boolean;
  note?: ReactNode; // a second line, e.g. "Waiting for a drone" or the hold note
}

export const ParcelCard = ({ category, shop, trackingNumber, meta, metaKind, action, onAction, disabled, note }: ParcelCardProps) => (
  <article className={s.card}>
    <span className={s.category}>
      <Image src={categoryIcon[category]} width={28} height={30} alt="" />
    </span>
    <div className={s.info}>
      <p className={s.shop}>{shop}</p>
      <p className={s.row}>
        <span className={s.number}>{trackingNumber}</span>
        <span className={metaKind === 'time' ? s.time : s.date}>{meta}</span>
      </p>
      {note && <div className={s.note}>{note}</div>}
    </div>
    <button
      type="button"
      className={`${s.action} ${action === 'pay' ? s.pay : ''}`}
      aria-label={`${actionIcon[action].label} ${trackingNumber}`}
      onClick={onAction}
      disabled={disabled}
    >
      <Icon src={actionIcon[action].src} size={action === 'pay' ? 24 : 18} />
    </button>
  </article>
);
