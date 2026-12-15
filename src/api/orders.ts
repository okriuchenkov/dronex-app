import { ApiError } from './errors';
import { commit, db, delay } from './store';
import type { Order, OrderStatus, Promo, Quote } from './types';

export async function listOrders(status?: OrderStatus): Promise<Order[]> {
  await delay();
  return db.orders.filter((o) => !status || o.status === status);
}

export async function getOrder(id: string): Promise<Order> {
  await delay();
  const order = db.orders.find((o) => o.id === id);
  if (!order) throw new ApiError(404, 'Order not found');
  return order;
}

// Mock payment: the CVV is only checked here and goes nowhere else.
export async function payOrder(id: string, { cardId, cvv, promoId }: { cardId: string; cvv: string; promoId?: string }): Promise<Order> {
  const order = await getOrder(id); // awaits delay(), so the status check below sees any payment that won the race
  if (order.status !== 'awaiting_payment') throw new ApiError(409, 'This order has already been paid');
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  if (!cardId) throw new ApiError(400, 'Choose a card', 'cardId'); // which card: the server checks it from Task 11
  if (promoId && !db.promos.some((p) => p.id === promoId)) throw new ApiError(400, 'Promo not found', 'promoId');
  const paid: Order = { ...order, status: 'in_progress' };
  commit({ orders: db.orders.map((o) => (o.id === id ? paid : o)) });
  return paid;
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
