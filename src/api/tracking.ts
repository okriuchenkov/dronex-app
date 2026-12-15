import { api } from './http';
import type { components } from './schema';
import type { Stage, TrackingUpdate } from './types';

type Tracking = components['schemas']['TrackingOut'];

const stages: Stage[] = ['accepted', 'sent', 'arriving', 'delivered'];
// Share of the flight at which each stage starts (as on the server): when the next one is due, ask the server again.
const starts = [0, 0.05, 0.7, 1];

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

// Route, paid time, duration and stages come from the server; the browser only moves the drone along the route
// by its own clock (1 s timer). Stage and stage times are always the server's. In M4 a WebSocket replaces this.
export function subscribeTracking(orderId: string, onUpdate: (u: TrackingUpdate) => void): () => void {
  let t: Tracking | undefined;
  let asking = false;
  let stopped = false;

  const tick = () => {
    if (!t || stopped) return;
    const route = t.route as [number, number][];
    const delivered = t.stage === 'delivered';
    const progress = delivered ? 1 : Math.min(1, Math.max(0, (Date.now() - Date.parse(t.paidAt)) / (t.durationS * 1000)));
    const at = new Map(t.stages.map((s) => [s.stage as Stage, s.at as string]));
    onUpdate({
      orderId, route, position: pointAt(route, progress), progress, stage: t.stage as Stage, eta: t.eta,
      stages: stages.map((stage) => ({ stage, at: at.get(stage) })),
    });
    if (delivered) clearInterval(timer);
    else if (!asking && progress >= starts[t.stages.length]) ask();
  };

  const ask = () => {
    asking = true;
    api<Tracking>('GET', `/orders/${encodeURIComponent(orderId)}/tracking`).then(
      (r) => (t = r),
      () => t || clearInterval(timer), // not found / not paid: nothing to track (the page shows why); later errors: retry on the next tick
    ).finally(() => {
      asking = false;
      tick();
    });
  };

  const timer = setInterval(tick, 1000);
  ask();
  return () => {
    stopped = true;
    clearInterval(timer);
  };
}
