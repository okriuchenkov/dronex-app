'use client';

import { useEffect, useState } from 'react';

import { clearNotices, listNotices, markNoticesRead, useApi } from '@/api';

import { AppHeader } from '../AppHeader/AppHeader';
import { EmptyState } from '../EmptyState/EmptyState';
import { Icon } from '../Icon/Icon';

import s from './NotificationsPage.module.css';

const time = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export const NotificationsPage = () => {
  const { data: notices } = useApi(listNotices, []);
  const [clearFailed, setClearFailed] = useState(false);

  // Opening the screen reads everything; the list on screen keeps its unread dots until the next visit.
  useEffect(() => { if (notices?.some((n) => !n.read)) markNoticesRead().catch(() => {}); }, [notices]);

  return (
    <div className={s.page}>
      <AppHeader title="Notifications" back="/home" />
      <main className={s.main}>
        <div className={s.head}>
          <h2 className={s.title}>Recent</h2>
          {!!notices?.length && (
            <button type="button" className={s.clear} onClick={() => { setClearFailed(false); clearNotices().catch((e) => e?.status !== 401 && setClearFailed(true)); }}>Clear all</button>
          )}
        </div>
        {clearFailed && <p role="alert" className={s.error}>Couldn’t clear notifications.</p>}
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
