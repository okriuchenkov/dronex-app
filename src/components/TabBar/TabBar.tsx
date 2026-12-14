import Link from 'next/link';

import { Icon } from '../Icon/Icon';

import s from './TabBar.module.css';

const tabs = [
  { id: 'home', href: '/home', label: 'Home', icon: '/icons/tab-home.svg' },
  { id: 'promo', href: '/promo', label: 'Promo', icon: '/icons/tab-promo.svg' },
  { id: 'profile', href: '/profile', label: 'Profile', icon: '/icons/tab-profile.svg' },
] as const;

export const TabBar = ({ active }: { active: (typeof tabs)[number]['id'] }) => (
  <nav className={s.bar} aria-label="Main">
    {tabs.map(({ id, href, label, icon }) => (
      <Link key={id} href={href} className={s.tab} aria-label={label} aria-current={id === active ? 'page' : undefined}>
        <Icon src={icon} />
      </Link>
    ))}
  </nav>
);
