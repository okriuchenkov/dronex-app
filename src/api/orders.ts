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
  if (!db.cards.some((c) => c.id === cardId)) throw new ApiError(400, 'Choose a card', 'cardId');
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
