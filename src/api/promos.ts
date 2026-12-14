import { ApiError } from './errors';
import { db, delay } from './store';
import type { Promo } from './types';

export async function listPromos(): Promise<Promo[]> {
  await delay();
  return db.promos;
}

export async function getPromo(id: string): Promise<Promo> {
  await delay();
  const promo = db.promos.find((p) => p.id === id);
  if (!promo) throw new ApiError(404, 'Promo not found');
  return promo;
}
