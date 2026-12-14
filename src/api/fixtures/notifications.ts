import type { Notice } from '../types';

// Notices point at delivered orders only.
export const notices: Notice[] = ['order-4', 'order-5', 'order-6', 'order-4', 'order-5'].map((orderId, i) => ({
  id: `notice-${i + 1}`, title: 'Your Shipping Delivered', body: 'Arriving in 5 minutes',
  createdAt: '2023-06-06T13:15:00', read: false, orderId,
}));
