import type { Order } from '../types';

// Dates are local time without zone, as shown in the mockups (06/06/2023, 1:15 PM, ETA 5:55 PM).
const address = 'New York, 34, Worth St.';

export const orders: Order[] = [
  { id: 'order-1', trackingNumber: 'FD554385773PW', shop: 'American Eagle', category: 'clothes', status: 'awaiting_payment',
    createdAt: '2023-06-06T10:20:00', address, amount: 22, taxes: 2.84 },
  { id: 'order-2', trackingNumber: 'FG345633445PN', shop: 'DXL', category: 'clothes', status: 'in_progress',
    createdAt: '2023-06-06T12:14:00', eta: '2023-06-06T13:15:00', address, amount: 35, taxes: 3.1 },
  { id: 'order-3', trackingNumber: 'GF838777484HH', shop: 'Colson Patisserie', category: 'food', status: 'in_progress',
    createdAt: '2023-06-06T12:40:00', eta: '2023-06-06T15:43:00', address, amount: 18, taxes: 1.6 },
  { id: 'order-4', trackingNumber: 'PS774512093US', shop: 'Pet Supplies Plus', category: 'animals', status: 'delivered',
    createdAt: '2023-06-06T09:30:00', eta: '2023-06-06T13:15:00', address, amount: 27, taxes: 2.4 },
  { id: 'order-5', trackingNumber: 'YY5433748333RF', shop: 'Meds Pharmacy', category: 'medicine', status: 'delivered',
    createdAt: '2023-06-06T14:10:00', eta: '2023-06-06T15:00:00', address, amount: 12, taxes: 1.07 },
  { id: 'order-6', trackingNumber: 'RE6377436673PP', shop: 'Samsung Service Center', category: 'electronics', status: 'delivered',
    createdAt: '2023-06-06T16:45:00', eta: '2023-06-06T17:55:00', address, amount: 49, taxes: 4.36 },
];

// Older deliveries for the history screen (/history): 21 delivered orders in total, May to March 2023.
const past: [string, Order['category']][] = [
  ['American Eagle', 'clothes'], ['Colson Patisserie', 'food'], ['Meds Pharmacy', 'medicine'], ['DXL', 'clothes'],
  ['Pet Supplies Plus', 'animals'], ['Samsung Service Center', 'electronics'], ['Colson Patisserie', 'food'],
];
orders.push(...Array.from({ length: 18 }, (_, i): Order => {
  const [shop, category] = past[i % past.length];
  const day = 28 - (i % 9) * 3; // 28, 25 … 4
  const month = ['05', '04', '03'][Math.floor(i / 6)];
  return { id: `order-${7 + i}`, trackingNumber: `HS${100200300 + i * 7919}US`, shop, category, status: 'delivered',
    createdAt: `2023-${month}-${String(day).padStart(2, '0')}T${String(9 + (i % 8)).padStart(2, '0')}:20:00`, address, amount: 10 + i, taxes: 1.2 };
}));
