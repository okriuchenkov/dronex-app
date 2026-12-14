import { cards } from './fixtures/cards';
import { notices } from './fixtures/notifications';
import { orders } from './fixtures/orders';
import { promos } from './fixtures/promos';
import { user } from './fixtures/user';

// In-memory mock DB. Mutations go through commit() so React (useApi) refetches. Reload resets it (spec).
const initial = () => structuredClone({ orders, user, cards, promos, notices, trackingStart: {} as Record<string, number> });
export type Db = ReturnType<typeof initial>;

export let db: Db = initial();
let version = 0;
const listeners = new Set<() => void>();

export function commit(patch: Partial<Db>): void {
  db = { ...db, ...patch };
  version++;
  listeners.forEach((l) => l());
}

export function resetStore(): void {
  db = initial();
  commit({});
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const getVersion = () => version;

export const delay = (ms = 150) => new Promise<void>((r) => setTimeout(r, ms));
