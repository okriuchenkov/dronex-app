import { commit, db, delay } from './store';
import type { Notice } from './types';

export async function listNotices(): Promise<Notice[]> {
  await delay();
  return [...db.notices].sort((a, b) => b.createdAt.localeCompare(a.createdAt)); // newest first ("Recent")
}

export async function unreadCount(): Promise<number> {
  await delay();
  return db.notices.filter((n) => !n.read).length;
}

export async function clearNotices(): Promise<void> {
  await delay();
  commit({ notices: [] });
}
