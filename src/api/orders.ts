import { ApiError } from './errors';
import { api } from './http';
import { db, delay } from './store';
import type { Order, OrderStatus, Promo, Quote } from './types';

export const listOrders = (status?: OrderStatus) => api<Order[]>('GET', `/orders${status ? `?status=${status}` : ''}`);

export const getOrder = (id: string) => api<Order>('GET', `/orders/${encodeURIComponent(id)}`);

// Test-mode payment: the CVV is checked here and goes nowhere; the server gets only the card id and the promo id
// (it answers 422 to a body with `cvv`). Status, paid time and discount come back from the server.
export async function payOrder(id: string, { cardId, cvv, promoId }: { cardId: string; cvv: string; promoId?: string }): Promise<Order> {
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  return api<Order>('POST', `/orders/${encodeURIComponent(id)}/pay`, promoId ? { cardId, promoId } : { cardId });
}

const cents = (n: number) => Math.round(n * 100) / 100;

export function quote(order: Order, promo?: Promo): Quote {
  const discount = cents((order.amount * (promo?.discountPercent ?? 0)) / 100);
  return { amount: order.amount, discount, taxes: order.taxes, total: cents(order.amount - discount + order.taxes) };
}

export function matchesQuery(order: Order, query: string): boolean {
  return order.trackingNumber.toLowerCase().includes(query.trim().toLowerCase());
}

// Delivery history: newest first, searched over ALL delivered orders (number or shop), then paged.
// ponytail: remove the localStorage switches when the real backend arrives (M2).
// Dev/e2e switches in localStorage: `dronex.mock.history` = "empty" (no deliveries) or "fail-more" (the next
// page request, offset > 0, fails once).
export async function listHistory({ query = '', offset = 0, limit = 10 }: { query?: string; offset?: number; limit?: number } = {}): Promise<{ items: Order[]; total: number }> {
  await delay();
  const mode = typeof window === 'undefined' ? null : localStorage.getItem('dronex.mock.history');
  if (mode === 'fail-more' && offset > 0) {
    localStorage.removeItem('dronex.mock.history');
    throw new ApiError(503, 'Couldn’t load more deliveries.');
  }
  const q = query.trim().toLowerCase();
  const all = mode === 'empty' ? [] : db.orders
    .filter((o) => o.status === 'delivered' && (!q || o.trackingNumber.toLowerCase().includes(q) || o.shop.toLowerCase().includes(q)))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  return { items: all.slice(offset, offset + limit), total: all.length };
}
