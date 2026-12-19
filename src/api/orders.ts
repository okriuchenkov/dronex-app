import { ApiError } from './errors';
import { api } from './http';
import type { Cart } from './cart';
import type { AddressSuggestion } from './delivery';
import type { Order, OrderStatus, Promo, Quote } from './types';

export const listOrders = (status?: OrderStatus) => api<Order[]>('GET', `/orders${status ? `?status=${status}` : ''}`);

export const getOrder = (id: string) => api<Order>('GET', `/orders/${encodeURIComponent(id)}`);

// Demo payment with a saved card (method "card"): the CVV is checked here and goes nowhere; the server gets only the card id and the promo id
// (it answers 422 to a body with `cvv`). Status, paid time and discount come back from the server.
export async function payOrder(id: string, { cardId, cvv, promoId, version }: { cardId: string; cvv: string; promoId?: string; version: number }): Promise<Order> {
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  const body = { method: 'card', cardId, version };
  return api<Order>('POST', `/orders/${encodeURIComponent(id)}/pay`, promoId ? { ...body, promoId } : body);
}

// plata by mono: the answer is mono's payment page, the browser goes there; the order is paid when mono says so.
export const payWithMono = (id: string, version: number, promoId?: string) =>
  api<{ pageUrl: string }>('POST', `/orders/${encodeURIComponent(id)}/pay`, promoId ? { method: 'mono', promoId, version } : { method: 'mono', version });

// The unpaid order moves to another address; `version` is the one the user saw (409 order_changed if it moved on).
export const changeAddress = (id: string, address: AddressSuggestion, version: number) =>
  api<Order>('PATCH', `/orders/${encodeURIComponent(id)}/address`, { address, version });

// Demo accounts only: the order's drone breaks down before takeoff. The new takeoff time arrives as an `order` message.
export const simulateBreakdown = (id: string) => api<unknown>('POST', `/orders/${encodeURIComponent(id)}/breakdown`);

export const cancelOrder = (id: string) => api<Order>('POST', `/orders/${encodeURIComponent(id)}/cancel`);

// The goods of an unpaid order no longer fit: it is cancelled and the cart becomes its lines that are still available.
export const backToCart = (id: string) => api<Cart>('POST', `/orders/${encodeURIComponent(id)}/back-to-cart`);

// Asks the server to check a pending mono payment with mono (it does so only after a pause); changes nothing for the cache.
export const checkPayment = (id: string) => api<Order>('POST', `/orders/${encodeURIComponent(id)}/payment/check`, undefined, true);

// ₴ the same as the invoice for mono: round half up (cents × rate) in integers (the rate is a decimal string, e.g. "41.5").
export function uahTotal(order: Order, promo?: Promo): number | undefined {
  if (!order.uahPerUsd) return undefined;
  const [int, frac = ''] = order.uahPerUsd.split('.');
  const num = BigInt(int + frac);
  const den = BigInt('1' + '0'.repeat(frac.length));
  const cents = BigInt(Math.round(quote(order, promo).total * 100));
  return Number((BigInt(2) * cents * num + den) / (BigInt(2) * den)) / 100;
}

// Integer cents, the discount rounded half up like the server's Decimal (a float here is off by a cent on exact halves).
// The total is what the server charges (payments.total_usd): goods + delivery − discount (on delivery only) + taxes.
export function quote(order: Order, promo?: Promo): Quote {
  const goods = order.goods ?? 0;
  const ac = Math.round(order.amount * 100);
  const dc = Math.floor((ac * (promo?.discountPercent ?? 0) + 50) / 100);
  const total = (Math.round(goods * 100) + ac - dc + Math.round(order.taxes * 100)) / 100;
  return { goods, amount: order.amount, discount: dc / 100, taxes: order.taxes, total };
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
