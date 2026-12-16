import { ApiError } from './errors';
import { api } from './http';
import { isOpen, subscribe } from './realtime';
import type { components } from './schema';
import type { Stage, TrackingUpdate } from './types';

type Tracking = components['schemas']['TrackingOut'];

const stages: Stage[] = ['accepted', 'sent', 'arriving', 'delivered'];
const POLL_MS = 2000; // the WebSocket carries ticks; this poll runs only while it is down

// The flight is the server's (backend/app/flight.py): position, stage, ETA and events come from it as they are.
// One request at a time; a failed one is simply retried by the next poll. Ticks (position, progress, stage, ETA) come
// over the WebSocket; an event or a new stage there makes one full request.
export function subscribeTracking(orderId: string, onUpdate: (u: TrackingUpdate) => void): () => void {
  let asking = false;
  let again = false; // a message came while a request was in flight: its answer may predate it
  let stopped = false;
  let last: TrackingUpdate | undefined;

  const stop = () => {
    stopped = true;
    clearInterval(timer);
    unsubscribe();
  };

  const ask = () => {
    if (stopped) return;
    if (asking) {
      again = true;
      return;
    }
    asking = true;
    api<Tracking>('GET', `/orders/${encodeURIComponent(orderId)}/tracking`).then(
      (t) => {
        if (stopped) return;
        const at = new Map(t.stages.map((s) => [s.stage, s.at]));
        onUpdate(last = {
          orderId, route: t.route as [number, number][], position: t.position, progress: t.progress, stage: t.stage,
          eta: t.eta, departsAt: t.departsAt, status: t.status, events: t.events, stages: stages.map((stage) => ({ stage, at: at.get(stage) })),
        });
        if (t.stage === 'delivered') stop();
      },
      (e) => {
        // not found / not paid / cancelled: nothing to track (the page shows why)
        if (e instanceof ApiError && (e.status === 404 || e.status === 409)) stop();
      },
    ).finally(() => {
      asking = false;
      if (again) {
        again = false;
        ask();
      }
    });
  };

  const unsubscribe = subscribe(orderId, (m) => {
    if (m.type === 'tick' && last) onUpdate(last = { ...last, position: m.position, progress: m.progress, stage: m.stage, eta: m.eta });
    else if (m.type === 'event' || m.type === 'stage') ask();
  });
  const timer = setInterval(() => isOpen() || asking || ask(), POLL_MS);
  ask();
  return stop;
}
