import { notices } from './fixtures/notifications';
import { orders } from './fixtures/orders';
import { promos } from './fixtures/promos';
import { user } from './fixtures/user';
import { invalidate } from './http';
import type { Session } from './types';

// In-memory mock DB. Mutations go through commit() so React (useApi) refetches. Reload resets it (spec).
const initial = () => structuredClone({ orders, promos, notices, trackingStart: {} as Record<string, number> });
export type Db = ReturnType<typeof initial>;

export let db: Db = initial();

export function commit(patch: Partial<Db>): void {
  db = { ...db, ...patch };
  invalidate();
}

export function resetStore(): void {
  db = initial();
  commit({});
}

// ponytail: the fixtures are the demo account's data; any other signed-in account starts empty
// (no orders, notices). Goes away with the mocks (Tasks 11–12, 15).
let account = user.email;
export function setAccount({ email }: Session): void {
  if (email === account) return;
  account = email;
  const fresh = initial();
  db = email === user.email ? fresh : { ...fresh, orders: [], notices: [] };
  invalidate();
}

export const delay = (ms = 150) => new Promise<void>((r) => setTimeout(r, ms));
