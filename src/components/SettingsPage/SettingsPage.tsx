'use client';

import Link from 'next/link';
import { useState, useSyncExternalStore } from 'react';

import { languageName } from '@/lib/languages';
import { getLanguage } from '@/lib/prefs';
import { getTheme, setTheme, subscribeTheme } from '@/lib/theme';

import { AppHeader } from '../AppHeader/AppHeader';
import { Icon } from '../Icon/Icon';
import { Switch } from '../Switch/Switch';

import s from './SettingsPage.module.css';

export const SettingsPage = () => {
  // RequireSession renders children on the client only, so reading localStorage here is hydration-safe.
  const [lang] = useState(getLanguage);
  const dark = useSyncExternalStore(subscribeTheme, () => getTheme() === 'dark', () => true);

  return (
    <div className={s.page}>
      <AppHeader title="Settings" back="/home" />
      <main className={s.main}>
        <ul className={s.list}>
          <li>
            <Link href="/language" className={s.row}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img className={s.flag} src={`/flags/${lang}.svg`} alt="" width={40} height={40} />
              <span className={s.label}>Language</span>
              <span className={s.value}>{languageName(lang)}</span>
              <span className={s.chevron}><Icon src="/arrow_back.svg" size={14} /></span>
            </Link>
          </li>
          <li className={s.row}>
            <Switch
              label="Dark theme"
              checked={dark}
              onChange={(v) => setTheme(v ? 'dark' : 'light')}
            />
          </li>
        </ul>
        <p className={s.hint}>The app interface stays in English for now; your language choice is saved.</p>
      </main>
    </div>
  );
};
