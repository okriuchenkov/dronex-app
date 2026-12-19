import { ApiError } from './errors';
import { api } from './http';
import type { components } from './schema';

export type Cart = components['schemas']['CartOut'];
export type CartLine = components['schemas']['CartLine'];
export type ShopRef = components['schemas']['ShopRef'];

export const getCart = () => api<Cart>('GET', '/cart');

// Never checks or holds stock (the cart shows what is left). Another shop's cart: 409 cart_other_shop, unless `replace`.
export const addToCart = (stockId: string, quantity: number, replace = false) => api<Cart>('POST', '/cart/items', { stockId, quantity, replace });
export const setLineQuantity = (lineId: string, quantity: number) => api<Cart>('PATCH', `/cart/items/${lineId}`, { quantity });
export const removeLine = (lineId: string) => api<Cart>('DELETE', `/cart/items/${lineId}`);

// The shop whose items block an add (409 cart_other_shop carries it in the body), else undefined.
export const otherShop = (e: unknown) => (e instanceof ApiError && e.code === 'cart_other_shop' ? (e.body.shop as ShopRef) : undefined);
