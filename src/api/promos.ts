import { api } from './http';
import type { Promo } from './types';

// Promos valid today; `used` = this user has already spent it (the server refuses a second use).
export const listPromos = () => api<Promo[]>('GET', '/promos');
