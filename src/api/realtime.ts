import { api, invalidate } from './http';
import type { components } from './schema';

export type RealtimeMessage = components['schemas']['WsMessage'];
type Delivered = components['schemas']['WsDelivered'];

// One WebSocket per tab, open while anything listens. The server (backend/app/realtime.py) needs a one-time ticket
// per connection; the ticket comes through the proxy (session cookie), the socket goes straight to the API.
// A dropped socket is reopened after 1, 2, 4 … 30 s with a new ticket; meanwhile `isOpen()` is false and callers poll.
const orders = new Map<string, Set<(m: RealtimeMessage) => void>>();
const deliveredCbs = new Set<(d: Delivered) => void>();
let ws: WebSocket | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;
let failures = 0;
let connecting = false;

export const isOpen = () => ws?.readyState === WebSocket.OPEN;
const wanted = () => orders.size > 0 || deliveredCbs.size > 0;
const subscribeMsg = (id: string) => JSON.stringify({ type: 'subscribe', orderId: id });

// Lists (history, home) refetch once for a burst of messages, 50 ms after its last one: a new socket's first tick names
// every order of the user, each in its own frame (its own task, so a microtask would not merge them).
let pending: ReturnType<typeof setTimeout> | undefined;
function refetchLists() {
  clearTimeout(pending);
  pending = setTimeout(invalidate, 50);
}

function retry() {
  clearTimeout(timer);
  if (!wanted()) return;
  timer = setTimeout(connect, Math.min(1000 * 2 ** failures++, 30_000));
}

async function connect() {
  if (connecting || ws || !wanted()) return;
  connecting = true;
  try {
    const { ticket, url } = await api<{ ticket: string; url: string }>('POST', '/realtime/ticket', undefined, true);
    if (!wanted()) return;
    const sock = (ws = new WebSocket(`${url}?ticket=${encodeURIComponent(ticket)}`));
    sock.onopen = () => {
      failures = 0;
      orders.forEach((_, id) => sock.send(subscribeMsg(id)));
    };
    sock.onmessage = (e) => {
      let m: RealtimeMessage;
      try {
        m = JSON.parse(e.data);
      } catch {
        return;
      }
      if (m.type === 'delivered') deliveredCbs.forEach((cb) => cb(m));
      else orders.get(m.orderId)?.forEach((cb) => cb(m));
      if (m.type === 'delivered' || m.type === 'order') refetchLists();
    };
    sock.onclose = () => {
      if (ws === sock) ws = undefined;
      retry();
    };
  } catch {
    retry();
  } finally {
    connecting = false;
  }
}

function release() {
  if (wanted()) return;
  clearTimeout(timer);
  clearTimeout(pending);
  failures = 0;
  const sock = ws;
  ws = undefined;
  sock?.close();
}

export function subscribe(orderId: string, onMessage: (m: RealtimeMessage) => void): () => void {
  const set = orders.get(orderId) ?? new Set();
  orders.set(orderId, set);
  set.add(onMessage);
  if (isOpen() && set.size === 1) ws!.send(subscribeMsg(orderId));
  connect();
  return () => {
    set.delete(onMessage);
    if (!set.size) orders.delete(orderId);
    release();
  };
}

export function onDelivered(cb: (d: Delivered) => void): () => void {
  deliveredCbs.add(cb);
  connect();
  return () => {
    deliveredCbs.delete(cb);
    release();
  };
}
