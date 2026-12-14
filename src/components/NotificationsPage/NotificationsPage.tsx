'use client';

import { clearNotices, listNotices, useApi } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';

import s from './NotificationsPage.module.css';

const time = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export const NotificationsPage = () => {
  const { data: notices } = useApi(listNotices, []);

  return (
    <div className={s.page}>
      <AppHeader title="Notifications" back="/home" />
      <main className={s.main}>
        <div className={s.head}>
          <h2 className={s.title}>Recent</h2>
          {!!notices?.length && (
            <button type="button" className={s.clear} onClick={() => clearNotices()}>Clear all</button>
          )}
        </div>
        {notices && !notices.length && <EmptyState title="No notifications" text="New updates will show up here" />}
        {!!notices?.length && (
          <ul className={s.list}>
            {notices.map((n) => (
              <li key={n.id} className={s.card}>
                {!n.read && <span className={s.dot} aria-label="Unread" role="img" />}
                <span className={s.icon}><Icon src="/arrow_icon.svg" size={24} /></span>
                <div className={s.info}>
                  <p className={s.name}>{n.title}</p>
                  <p className={s.body}>{n.body}</p>
                </div>
                <time className={s.time} dateTime={n.createdAt}>{time(n.createdAt)}</time>
              </li>
            ))}
          </ul>
        )}
      </main>
    </div>
  );
};
