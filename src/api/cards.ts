import { ApiError } from './errors';
import { commit, db, delay } from './store';
import type { Card, NewCardInput } from './types';

// Card data rule: validate the full number and CVV here, keep only brand + last4. Never store or log them.
const digits = (n: string) => n.replace(/\s/g, '');

export function isValidCardNumber(n: string): boolean {
  const d = digits(n);
  if (!/^\d{12,19}$/.test(d)) return false;
  let sum = 0;
  for (let i = 0; i < d.length; i++) {
    let x = Number(d[d.length - 1 - i]);
    if (i % 2) x = x * 2 > 9 ? x * 2 - 9 : x * 2;
    sum += x;
  }
  return sum % 10 === 0;
}

export function detectBrand(n: string): 'visa' | 'mastercard' | null {
  const d = digits(n);
  if (/^4/.test(d)) return 'visa';
  if (/^(5[1-5]|2[2-7])/.test(d)) return 'mastercard';
  return null;
}

function isFutureExp(exp: string): boolean {
  const m = /^(\d{2})\/(\d{2})$/.exec(exp);
  if (!m || +m[1] < 1 || +m[1] > 12) return false;
  return new Date(2000 + +m[2], +m[1]) > new Date(); // first day of the month after expiry
}

export async function listCards(): Promise<Card[]> {
  await delay();
  return db.cards;
}

export async function addCard({ holder, number, exp, cvv }: NewCardInput): Promise<Card> {
  await delay();
  if (!holder.trim()) throw new ApiError(400, 'Enter the cardholder name', 'holder');
  const brand = detectBrand(number);
  if (!isValidCardNumber(number) || !brand) throw new ApiError(400, 'Check the card number', 'number');
  if (!isFutureExp(exp)) throw new ApiError(400, 'Check the expiry date', 'exp');
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  const card: Card = {
    id: `card-${Date.now()}`, brand, last4: digits(number).slice(-4), holder: holder.trim(), exp, isDefault: db.cards.length === 0,
  };
  commit({ cards: [...db.cards, card] });
  return card;
}

export async function removeCard(id: string): Promise<void> {
  await delay();
  if (!db.cards.some((c) => c.id === id)) throw new ApiError(404, 'Card not found');
  const rest = db.cards.filter((c) => c.id !== id);
  if (rest.length && !rest.some((c) => c.isDefault)) rest[0] = { ...rest[0], isDefault: true };
  commit({ cards: rest });
}

export async function setDefaultCard(id: string): Promise<void> {
  await delay();
  if (!db.cards.some((c) => c.id === id)) throw new ApiError(404, 'Card not found');
  commit({ cards: db.cards.map((c) => ({ ...c, isDefault: c.id === id })) });
}

// Applies the edit-cards screen on "Save changes". A card that is already gone (404, e.g. removed by an earlier
// partially failed save) counts as removed, so a retry can finish the job.
export async function saveCardChanges(removeIds: string[], defaultId?: string): Promise<void> {
  for (const id of removeIds) {
    try {
      await removeCard(id);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
    }
  }
  if (defaultId) await setDefaultCard(defaultId);
}
