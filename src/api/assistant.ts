import { api } from './http';
import type { components } from './schema';

export interface AssistantButton { kind: 'live_map' | 'order' | 'cart'; orderId: string | null } // cart: no order

// The server builds the card (never the model); `card` is an untyped dict in schema.d.ts, so its three shapes are typed here.
type Money = { flightMinutes: number; total: number };
export interface AddressCard {
  title: string; orderId: string; trackingNumber: string; shop: string; category: string; from: string; to: string;
  now: Money; new: Money; takeoffInMinutes: number;
}
export interface CancelCard {
  title: string; totalRefund: number;
  orders: { orderId: string; trackingNumber: string; shop: string; category: string; refund: number; paid?: boolean }[]; // paid false: never paid, no refund (#337)
}
export interface AddToCartCard {
  title: string; product: string; variant: string; shop: string; image: string; price: number; quantity: number;
  total: number; note: string; replacesCartFrom: string | null; replacesItems: number | null; // units the replace removes; null: no replace, or a card from before
}
type ActionBase = Omit<components['schemas']['ActionOut'], 'card' | 'kind'>;
export type ActionOut = ({ kind: 'change_address'; card: AddressCard } | { kind: 'cancel'; card: CancelCard }
  | { kind: 'add_to_cart'; card: AddToCartCard }) & ActionBase;

export interface AssistantMessage {
  id: string; role: 'user' | 'assistant'; text: string; button: AssistantButton | null;
  sources: string[]; action: ActionOut | null; createdAt: string;
}

export type AssistantEvent =
  | { type: 'status' | 'delta'; text: string }
  | ({ type: 'button' } & AssistantButton)
  | { type: 'sources'; sources: string[] }
  | ({ type: 'confirm' } & ActionOut)
  | { type: 'done'; text: string }
  | { type: 'error'; code: string; message: string };

export const listMessages = () => api<AssistantMessage[]>('GET', '/assistant/messages');
// The card's button: confirm = true does it, false keeps things as they are. No model request; the server runs it at most once.
export const decideAction = (id: string, confirm: boolean) => api<ActionOut>('POST', `/assistant/actions/${id}`, { confirm });
export const clearChat = () => api<void>('POST', '/assistant/clear');

// POST /api/assistant/chat: a stream of server-sent events. A non-2xx answer (limits, demo only, busy) is JSON and
// becomes one `error` event with its `code`. Not through api(): it reads the body as a stream and is never retried.
export async function chat(message: string, onEvent: (e: AssistantEvent) => void, signal?: AbortSignal): Promise<void> {
  const fail = (code: string, text: string) => onEvent({ type: 'error', code, message: text });
  let res: Response;
  try {
    res = await fetch('/api/assistant/chat', {
      method: 'POST',
      signal,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone }),
    });
  } catch {
    return signal?.aborted ? undefined : fail('assistant_failed', 'Something went wrong, try again');
  }
  if (!res.ok || !res.body) {
    if (res.status === 401) window.dispatchEvent(new Event('dronex:signed-out'));
    const e = await res.json().catch(() => ({}));
    return fail(e.code ?? 'assistant_failed', e.message ?? 'Something went wrong, try again');
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = '';
  let ended = false;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += value.replace(/\r\n/g, '\n');
      for (let i = buf.indexOf('\n\n'); i >= 0; i = buf.indexOf('\n\n')) {
        const frame = buf.slice(0, i);
        buf = buf.slice(i + 2);
        const type = /^event: (.+)$/m.exec(frame)?.[1];
        const data = /^data: (.*)$/m.exec(frame)?.[1];
        if (!type || data === undefined) continue;
        onEvent({ ...JSON.parse(data), type } as AssistantEvent);
        if (type === 'done' || type === 'error') ended = true;
      }
    }
  } catch {
    if (signal?.aborted) return;
  }
  if (!ended && !signal?.aborted) fail('assistant_failed', 'Something went wrong, try again');
}
