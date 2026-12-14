import type { Notice } from '../types';
import { orders } from './orders';

// One notice per delivered order, stamped with its delivery time; the first (1:15 PM, as in 40-notifications) is unread.
export const notices: Notice[] = orders.filter((o) => o.status === 'delivered').slice(0, 5).map((o, i) => ({
  id: `notice-${i + 1}`, title: 'Your Shipping Delivered', body: `Order ${o.trackingNumber}`,
  createdAt: o.eta ?? o.createdAt, read: i > 0, orderId: o.id,
}));
