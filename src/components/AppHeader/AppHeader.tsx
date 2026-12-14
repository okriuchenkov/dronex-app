'use client';

import Link from 'next/link';
import { useRef, useState } from 'react';

import { unreadCount, useApi } from '@/api';

import { Icon } from '../Icon/Icon';
import { SideMenu } from '../SideMenu/SideMenu';
import { TextField } from '../TextField/TextField';

import s from './AppHeader.module.css';

interface AppHeaderProps {
  title?: string;
  back?: string; // href: shows a Back button instead of the bell
  search?: { value: string; onChange: (v: string) => void };
}

export const AppHeader = ({ title, back, search }: AppHeaderProps) => {
  const [open, setOpen] = useState(false);
  const { data: unread = 0 } = useApi(unreadCount, []);
  const menuButton = useRef<HTMLButtonElement>(null);

  return (
  <>
    <header data-theme="dark" className={`${s.header} ${search ? s.tall : ''}`}>
      <div className={s.bar}>
        {back ? (
          <Link href={back} className={s.round} aria-label="Back">
            <Icon src="/arrow_back.svg" size={14} />
          </Link>
        ) : (
          <Link href="/notifications" className={s.round} aria-label={`Notifications, ${unread} unread`}>
            {unread > 0 && <span className={s.badge}>{unread}</span>}
            <Icon src="/bell_icon.svg" />
          </Link>
        )}
        {title && <h1 className={s.title}>{title}</h1>}
        <button ref={menuButton} type="button" className={s.round} aria-label="Menu" onClick={() => setOpen(true)}>
          <Icon src="/menu_icon.svg" />
        </button>
      </div>
      {search && (
        <>
          <h1 className={s.lead}>Stay informed about your package&apos;s location</h1>
          <div className={s.search}>
            <TextField
              value={search.value}
              onChange={search.onChange}
              placeholder="Enter your tracking number"
              type="search"
              variant="pill"
              inputMode="search"
              trailing={<span className={s.go}><Icon src="/search_icon.svg" /></span>}
            />
          </div>
        </>
      )}
    </header>
    {/* outside <header>: the menu follows the page theme, the header is always dark */}
    <SideMenu open={open} onClose={() => { setOpen(false); menuButton.current?.focus(); }} />
  </>
  );
};
