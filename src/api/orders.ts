import { ApiError } from './errors';
import { api } from './http';
import type { Order, OrderStatus, Promo, Quote } from './types';

export const listOrders = (status?: OrderStatus) => api<Order[]>('GET', `/orders${status ? `?status=${status}` : ''}`);

export const getOrder = (id: string) => api<Order>('GET', `/orders/${encodeURIComponent(id)}`);

// Demo payment with a saved card (method "card"): the CVV is checked here and goes nowhere; the server gets only the card id and the promo id
// (it answers 422 to a body with `cvv`). Status, paid time and discount come back from the server.
export async function payOrder(id: string, { cardId, cvv, promoId }: { cardId: string; cvv: string; promoId?: string }): Promise<Order> {
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  const body = { method: 'card', cardId };
  return api<Order>('POST', `/orders/${encodeURIComponent(id)}/pay`, promoId ? { ...body, promoId } : body);
}

const cents = (n: number) => Math.round(n * 100) / 100;

export function quote(order: Order, promo?: Promo): Quote {
  const discount = cents((order.amount * (promo?.discountPercent ?? 0)) / 100);
  return { amount: order.amount, discount, taxes: order.taxes, total: cents(order.amount - discount + order.taxes) };
}

export function matchesQuery(order: Order, query: string): boolean {
  return order.trackingNumber.toLowerCase().includes(query.trim().toLowerCase());
}

// Delivery history: newest delivery first, searched on the server (number or shop), paged by an opaque cursor.
export const listHistory = ({ query = '', cursor, limit = 10 }: { query?: string; cursor?: string | null; limit?: number } = {}) => {
  const params = new URLSearchParams({ query, limit: String(limit) });
  if (cursor) params.set('cursor', cursor);
  return api<{ items: Order[]; nextCursor: string | null }>('GET', `/history?${params}`);
};
