import { ApiError } from './errors';
import { api } from './http';
import type { components } from './schema';
import type { Stage, TrackingUpdate } from './types';

type Tracking = components['schemas']['TrackingOut'];

const stages: Stage[] = ['accepted', 'sent', 'arriving', 'delivered'];
// Share of the flight at which each stage starts (as on the server): when the next one is due, ask the server again.
const starts = [0, 0.05, 0.7, 1];
const RETRY_MS = 3000; // pause after a failed request

function pointAt(route: [number, number][], progress: number): [number, number] {
  const seg = route.slice(1).map((p, i) => Math.hypot(p[0] - route[i][0], p[1] - route[i][1]));
  let left = progress * seg.reduce((a, b) => a + b, 0);
  for (let i = 0; i < seg.length; i++) {
    if (left <= seg[i]) {
      const t = seg[i] ? left / seg[i] : 0;
      return [route[i][0] + (route[i + 1][0] - route[i][0]) * t, route[i][1] + (route[i + 1][1] - route[i][1]) * t];
    }
    left -= seg[i];
  }
  return route[route.length - 1];
}

// ponytail: progress uses the browser clock as is; a clock that is behind shows stages and Delivered that much later
// (a clock that is ahead just asks once a second until the server agrees). Offset by server time comes with M4's WebSocket.
const progressOf = (t: Tracking) =>
  t.stage === 'delivered' ? 1 : Math.min(1, Math.max(0, (Date.now() - Date.parse(t.paidAt)) / (t.durationS * 1000)));

// Route, paid time, duration and stages come from the server; the browser only moves the drone along the route
// by its own clock. Stage and stage times are always the server's. In M4 a WebSocket replaces this.
// Requests are decided only by the 1 s timer: at most one a second, none for RETRY_MS after an error.
export function subscribeTracking(orderId: string, onUpdate: (u: TrackingUpdate) => void): () => void {
  let t: Tracking | undefined;
  let asking = false;
  let stopped = false;
  let waitUntil = 0;

  const render = () => {
    if (!t || stopped) return;
    const route = t.route as [number, number][];
    const progress = progressOf(t);
    const at = new Map(t.stages.map((s) => [s.stage as Stage, s.at as string]));
    onUpdate({
      orderId, route, position: pointAt(route, progress), progress, stage: t.stage as Stage, eta: t.eta,
      stages: stages.map((stage) => ({ stage, at: at.get(stage) })),
    });
    if (t.stage === 'delivered') clearInterval(timer);
  };

  const ask = () => {
    asking = true;
    api<Tracking>('GET', `/orders/${encodeURIComponent(orderId)}/tracking`).then(
      (r) => (t = r),
      (e) => {
        // not found / not paid: nothing to track (the page shows why); other errors: retry after a pause
        if (!t && e instanceof ApiError && (e.status === 404 || e.status === 409)) clearInterval(timer);
        else waitUntil = Date.now() + RETRY_MS;
      },
    ).finally(() => {
      asking = false;
      render(); // only draw: the next request is the timer's call
    });
  };

  const tick = () => {
    render();
    if (!asking && Date.now() >= waitUntil && (!t || progressOf(t) >= starts[t.stages.length])) ask();
  };

  const timer = setInterval(tick, 1000);
  ask();
  return () => {
    stopped = true;
    clearInterval(timer);
  };
}
