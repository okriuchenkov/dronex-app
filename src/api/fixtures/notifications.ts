import type { Notice } from '../types';
import { orders } from './orders';

// One notice per delivered order (the 5 latest), stamped with its delivery time; only the newest is unread.
const delivered = orders.filter((o) => o.status === 'delivered').map((o) => ({ ...o, at: o.eta ?? o.createdAt }));
export const notices: Notice[] = delivered.sort((a, b) => b.at.localeCompare(a.at)).slice(0, 5).map((o, i) => ({
  id: `notice-${i + 1}`, title: 'Your Shipping Delivered', body: `Order ${o.trackingNumber}`,
  createdAt: o.at, read: i > 0, orderId: o.id,
}));
