'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';

import { ApiError, getMe, logout, useApi } from '@/api';
import { getTheme, setTheme, subscribeTheme } from '@/lib/theme';

import { Avatar } from '../Avatar/Avatar';
import { Icon } from '../Icon/Icon';
import { RateUsDialog } from '../RateUsDialog/RateUsDialog';
import { Switch } from '../Switch/Switch';

import s from './SideMenu.module.css';

const items = [
  { href: '/home', label: 'Home page', icon: '/home_icon.svg' },
  { href: '/transactions', label: 'Transactions', icon: '/icons/receipt.svg' },
  { href: '/support', label: 'Support', icon: '/support_icon.svg' },
  { href: '/settings', label: 'Settings', icon: '/settings_icon.svg' },
];

// Native <dialog>: showModal() gives focus trap and Esc; the caller returns focus in onClose.
export const SideMenu = ({ open, onClose }: { open: boolean; onClose: () => void }) => {
  const ref = useRef<HTMLDialogElement>(null);
  const path = usePathname();
  const { data: me } = useApi(getMe, []);
  const dark = useSyncExternalStore(subscribeTheme, () => getTheme() === 'dark', () => true);
  const [rate, setRate] = useState(false);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
    }
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <>
    <dialog
      ref={ref}
      className={s.menu}
      aria-label="Menu"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      {open && (
        <div className={s.panel}>
          <button type="button" className={s.close} aria-label="Close menu" onClick={onClose}>
            <Icon src="/close_menu_icon.svg" size={20} />
          </button>
          {me && (
            <div className={s.profile}>
              {/* new accounts have no avatar or city yet: the static picture, as in M1, and no empty pin */}
              <Avatar src={me.avatarUrl || '/avatar.png'} size={64} />
              <p className={s.name}>{me.name}</p>
              {me.city && <p className={s.city}><Icon src="/icons/pin.svg" size={20} />{me.city}</p>}
            </div>
          )}
          <div className={s.theme}>
          <Switch
            label="Dark theme"
            checked={dark}
            onChange={(v) => setTheme(v ? 'dark' : 'light')}
          />
          </div>
          <nav className={s.nav}>
            {items.map(({ href, label, icon }) => (
              <Link key={href} href={href} className={s.item} aria-current={path === href ? 'page' : undefined} onClick={onClose}>
                <Icon src={icon} />
                {label}
              </Link>
            ))}
            <button
              type="button"
              className={s.item}
              onClick={() => {
                setRate(true);
                onClose();
              }}
            >
              <Icon src="/rate_icon.svg" />
              Rate Us
            </button>
            <LogoutButton />
          </nav>
        </div>
      )}
    </dialog>
    <RateUsDialog open={rate} onClose={() => setRate(false)} onClosed={onClose} />
    </>
  );
};

// Inside the open panel, so its error resets when the menu closes.
function LogoutButton() {
  const router = useRouter();
  const [error, setError] = useState('');
  return (
    <>
      <button
        type="button"
        className={s.item}
        onClick={async () => {
          setError('');
          try {
            await logout();
          } catch (e) {
            // 401: the session is already gone, which is a log out too. Anything else (network, 5xx): the server
            // may still hold the session, so stay in the menu and say so.
            if (!(e instanceof ApiError && e.status === 401)) return setError('Couldn’t log out. Try again.');
          }
          router.push('/sign');
        }}
      >
        <Icon src="/log_out_icon.svg" />
        Log out
      </button>
      {error && <p role="alert" className={s.error}>{error}</p>}
    </>
  );
}
