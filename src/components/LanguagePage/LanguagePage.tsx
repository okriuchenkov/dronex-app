'use client';

import { useState } from 'react';

import { LANGUAGES } from '@/lib/languages';
import { getLanguage, setLanguage } from '@/lib/prefs';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { TextField } from '../TextField/TextField';

import s from './LanguagePage.module.css';

export const LanguagePage = () => {
  const [current, setCurrent] = useState(getLanguage); // client-only render (RequireSession)
  const [query, setQuery] = useState('');
  const q = query.trim().toLowerCase();
  const shown = LANGUAGES.filter((l) => l.name.toLowerCase().includes(q));

  return (
    <div className={s.page}>
      <AppHeader title="Language" back="/settings" />
      <main className={s.main}>
        <TextField value={query} onChange={setQuery} placeholder="Search language" type="search" variant="pill" inputMode="search" />
        {!shown.length && <EmptyState title="Nothing found" text={`No language matches “${query.trim()}”`} />}
        <div role="radiogroup" aria-label="Language" className={s.list}>
          {shown.map(({ code, name }) => (
            <label key={code} className={s.row}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img className={s.flag} src={`/flags/${code}.svg`} alt="" width={40} height={40} />
              <span className={s.name}>{name}</span>
              <input
                className={s.input}
                type="radio"
                name="language"
                checked={current === code}
                onChange={() => {
                  setLanguage(code);
                  setCurrent(code);
                }}
              />
              <span className={s.radio} aria-hidden="true" />
            </label>
          ))}
        </div>
      </main>
    </div>
  );
};
