import { api } from './http';
import type { components } from './schema';
import type { Order } from './types';

export type Shop = components['schemas']['ShopOut'];
export type AddressSuggestion = components['schemas']['Suggestion'];
export type DeliveryQuote = components['schemas']['QuoteOut'];
// No shopId: the cart's shop and goods (checkout). With one: the delivery of that shop only (the address change of an unpaid order).
export interface DeliveryInput { shopId?: string; address: AddressSuggestion }

export const listShops = () => api<Shop[]>('GET', '/shops');

// ponytail: server suggestions only (no Mapbox token path yet); add Mapbox Search here when a token is wanted.
export const suggestAddresses = (query: string) => api<AddressSuggestion[]>('GET', `/addresses/suggest?q=${encodeURIComponent(query)}`);

// Price and ETA come only from the server: the order is created from the same input, the client sends no amounts.
export const quoteDelivery = (input: DeliveryInput) => api<DeliveryQuote>('POST', '/orders/quote', input, true);

// One key per checkout: if the answer is lost and the user confirms again, the server gives back the same order.
export const createOrder = (input: DeliveryInput, idempotencyKey: string) =>
  api<Order>('POST', '/orders', input, false, { 'Idempotency-Key': idempotencyKey });
