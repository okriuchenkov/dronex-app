import type { Card } from '../types';

// Brand + last 4 only: full number and CVV are never stored.
export const cards: Card[] = [
  { id: 'card-1', brand: 'visa', last4: '0055', holder: 'Julia Mayer', exp: '09/28', isDefault: true },
  { id: 'card-2', brand: 'visa', last4: '8668', holder: 'Julia Mayer', exp: '03/29', isDefault: false },
];
