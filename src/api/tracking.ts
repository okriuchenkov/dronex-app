import { ApiError } from './errors';
import { api } from './http';
import type { components } from './schema';
import type { Stage, TrackingUpdate } from './types';

type Tracking = components['schemas']['TrackingOut'];

const stages: Stage[] = ['accepted', 'sent', 'arriving', 'delivered'];
const POLL_MS = 2000; // M4 Task 7: the WebSocket takes over, this poll stays as its fallback

// The flight is the server's (backend/app/flight.py): position, stage, ETA and events come from it as they are.
// One request at a time; a failed one is simply retried by the next poll.
export function subscribeTracking(orderId: string, onUpdate: (u: TrackingUpdate) => void): () => void {
  let asking = false;
  let stopped = false;

  const stop = () => {
    stopped = true;
    clearInterval(timer);
  };

  const ask = () => {
    if (asking || stopped) return;
    asking = true;
    api<Tracking>('GET', `/orders/${encodeURIComponent(orderId)}/tracking`).then(
      (t) => {
        if (stopped) return;
        const at = new Map(t.stages.map((s) => [s.stage, s.at]));
        onUpdate({
          orderId, route: t.route as [number, number][], position: t.position, progress: t.progress, stage: t.stage,
          eta: t.eta, departsAt: t.departsAt, status: t.status, events: t.events, stages: stages.map((stage) => ({ stage, at: at.get(stage) })),
        });
        if (t.stage === 'delivered') stop();
      },
      (e) => {
        // not found / not paid (or cancelled since): nothing to track, the page shows why
        if (e instanceof ApiError && (e.status === 404 || e.status === 409)) stop();
      },
    ).finally(() => (asking = false));
  };

  const timer = setInterval(ask, POLL_MS);
  ask();
  return stop;
}
