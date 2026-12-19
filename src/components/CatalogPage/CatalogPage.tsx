'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { listProducts, useApi } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { CartButton } from '../CartButton/CartButton';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';
import { LoadError } from '../LoadError/LoadError';
import { TextField } from '../TextField/TextField';

import s from './CatalogPage.module.css';

const CATEGORIES = [
  { label: 'Pharmacy', value: 'medicine', icon: '/medicine_icon.svg' },
  { label: 'Clothes', value: 'clothes', icon: '/clothes_icon.svg' },
  { label: 'Bakery', value: 'food', icon: '/food_icon.svg' },
  { label: 'Pet store', value: 'animals', icon: '/animals_icon.svg' },
  { label: 'Electronics', value: 'electronics', icon: '/electronic_icon.svg' },
];

const usd = (n: number) => `$${Number.isInteger(n) ? n : n.toFixed(2)}`;

export const CatalogPage = () => {
  const [query, setQuery] = useState('');
  const [q, setQ] = useState(''); // the debounced query the server gets
  const [category, setCategory] = useState<string>();
  const { data: products, error, reload } = useApi(() => listProducts(q, category), [q, category]);

  useEffect(() => {
    const t = setTimeout(() => setQ(query.trim()), 300);
    return () => clearTimeout(t);
  }, [query]);

  return (
    <div className={s.page}>
      <AppHeader title="Catalog" back="/home" end={<CartButton />} />
      <main className={s.main}>
        <div className={s.search}>
          <TextField
            value={query}
            onChange={setQuery}
            placeholder="Search products"
            type="search"
            variant="pill"
            inputMode="search"
            trailing={
              <>
                {query && (
                  <button type="button" className={s.clear} aria-label="Clear" onClick={() => { setQuery(''); setQ(''); }}>
                    <Icon src="/icons/close.svg" size={20} />
                  </button>
                )}
                <span className={s.go}><Icon src="/search_icon.svg" /></span>
              </>
            }
          />
        </div>
        <div className={s.chips} role="group" aria-label="Category">
          {CATEGORIES.map((c) => (
            <button key={c.value} type="button" className={s.chip} aria-pressed={category === c.value} onClick={() => setCategory(category === c.value ? undefined : c.value)}>
              <span className={s.disc} data-theme="dark"><Icon src={c.icon} size={18} /></span>
              {c.label}
            </button>
          ))}
        </div>
        {error && !products ? (
          <div className={s.state}><LoadError message="Couldn’t load the catalog." onRetry={reload} /></div>
        ) : !products ? (
          <ul className={s.grid} aria-hidden="true">
            {Array.from({ length: 6 }, (_, i) => <li key={i} className={`${s.card} ${s.skeleton}`} />)}
          </ul>
        ) : !products.length ? (
          <div className={s.state}>
            <EmptyState title="Nothing found" text={q ? `No product matches “${q}”. Check the spelling or pick a category.` : 'Check the spelling or pick a category.'} />
          </div>
        ) : (
          <ul className={s.grid}>
            {products.map((p) => (
              <li key={p.id}>
                <Link href={`/catalog/${p.id}`} className={s.card}>
                  <span className={s.photo}><Image src={p.image} alt="" fill sizes="167px" /></span>
                  <span className={s.name}>{p.name}</span>
                  {/* ponytail: the list API has no variant price range, so "from" is always true as a lower bound */}
                  <b className={s.price}>from {usd(p.fromPrice)}</b>
                  <small className={s.shops}>{p.shopCount === 1 ? p.shopName : `${p.shopCount} shops`}</small>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </main>
    </div>
  );
};
