'use client';

import Link from 'next/link';

import { getCart, useApi } from '@/api';

import { Icon } from '../Icon/Icon';

import s from './CartButton.module.css';

// The cart entry of the shop screens: a pill with the number of units (not lines); no badge when empty.
export const CartButton = () => {
  const { data: cart } = useApi(getCart, []);
  const count = cart?.lines.reduce((n, l) => n + l.quantity, 0) ?? 0;
  return (
    <Link href="/cart" className={s.pill} aria-label={count ? `Cart, ${count} item${count === 1 ? '' : 's'}` : 'Cart'}>
      {count > 0 && <span className={s.badge}>{count}</span>}
      <Icon src="/icons/cart.svg" />
    </Link>
  );
};
