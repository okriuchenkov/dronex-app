import { api } from './http';
import type { Notice } from './types';

export const listNotices = () => api<Notice[]>('GET', '/notices'); // newest first

export const unreadCount = async () => (await api<{ count: number }>('GET', '/notices/unread-count')).count;

// readOnly: the list stays as it was shown (unread dots) until the next visit; the badge refetches when its page mounts.
export const markNoticesRead = () => api<void>('POST', '/notices/read', undefined, true);

export const clearNotices = () => api<void>('POST', '/notices/clear');
