import { api } from './http';

export interface AssistantButton { kind: 'live_map' | 'order'; orderId: string }
export interface AssistantMessage { id: string; role: 'user' | 'assistant'; text: string; button: AssistantButton | null }

export type AssistantEvent =
  | { type: 'status' | 'delta'; text: string }
  | ({ type: 'button' } & AssistantButton)
  | { type: 'done'; text: string }
  | { type: 'error'; code: string; message: string };

export const listMessages = () => api<AssistantMessage[]>('GET', '/assistant/messages');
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
