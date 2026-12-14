import { db, delay } from './store';
import type { Promo } from './types';

export async function listPromos(): Promise<Promo[]> {
  await delay();
  return db.promos;
}

