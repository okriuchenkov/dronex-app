import { ApiError } from './errors';
import { api } from './http';
import type { Card, NewCardInput } from './types';

// Card data rule: validate the full number and CVV here, keep only brand + last4. Never store or log them.
const digits = (n: string) => n.replace(/[\s-]/g, ''); // as pasted from a password manager: spaces or dashes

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
  if (/^(5[1-5]|222[1-9]|22[3-9]\d|2[3-6]\d\d|27[01]\d|2720)/.test(d)) return 'mastercard'; // 51–55, 2221–2720
  return null;
}

function isFutureExp(exp: string): boolean {
  const m = /^(\d{2})\/(\d{2})$/.exec(exp);
  if (!m || +m[1] < 1 || +m[1] > 12) return false;
  return new Date(2000 + +m[2], +m[1]) > new Date(); // first day of the month after expiry
}

export async function listCards(): Promise<Card[]> {
  return api<Card[]>('GET', '/cards');
}

// Only {holder, brand, last4, exp} leave the browser; the server forbids any other field.
export async function addCard({ holder, number, exp, cvv }: NewCardInput): Promise<Card> {
  if (!holder.trim()) throw new ApiError(400, 'Enter the cardholder name', 'holder');
  if (/\d/.test(holder)) throw new ApiError(400, "The name can't contain digits", 'holder'); // a pasted card number stays here
  const brand = detectBrand(number);
  if (!isValidCardNumber(number) || !brand) throw new ApiError(400, 'Check the card number', 'number');
  if (!isFutureExp(exp)) throw new ApiError(400, 'Check the expiry date', 'exp');
  if (!/^\d{3,4}$/.test(cvv)) throw new ApiError(400, 'CVV must be 3 or 4 digits', 'cvv');
  return api<Card>('POST', '/cards', { holder: holder.trim(), brand, last4: digits(number).slice(-4), exp });
}

const removeCard = (id: string) => api<void>('DELETE', `/cards/${encodeURIComponent(id)}`);
const setDefaultCard = (id: string) => api<void>('PUT', `/cards/${encodeURIComponent(id)}/default`);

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
