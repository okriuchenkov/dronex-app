import { api } from './http';
import type { components } from './schema';

export type ProductSummary = components['schemas']['ProductOut'];
export type ProductDetail = components['schemas']['ProductDetail'];
export type Variant = components['schemas']['VariantOut'];
export type Offer = components['schemas']['OfferOut'];

// Search runs on the server; `category` is one of the shops' categories (types.ts Category), none = all.
export const listProducts = (q: string, category?: string) =>
  api<ProductSummary[]>('GET', `/products?q=${encodeURIComponent(q)}${category ? `&category=${category}` : ''}`);

export const getProduct = (id: string) => api<ProductDetail>('GET', `/products/${encodeURIComponent(id)}`);
