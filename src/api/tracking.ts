import { route } from './fixtures/route';
import { commit, db } from './store';
import type { Stage, TrackingUpdate } from './types';

// Client-side flight simulation; in M4 a WebSocket replaces it with the same shape.
const stageStarts: [Stage, number][] = [['accepted', 0], ['sent', 0.05], ['arriving', 0.7], ['delivered', 1]];

function pointAt(progress: number): [number, number] {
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

function update(orderId: string, progress: number, start: number, duration: number): TrackingUpdate {
  const iso = (p: number) => new Date(start + p * duration).toISOString();
  return {
    orderId,
    route,
    position: pointAt(progress),
    progress,
    stage: stageStarts.filter(([, from]) => progress >= from).at(-1)![0],
    eta: iso(1),
    stages: stageStarts.map(([stage, from]) => ({ stage, at: progress >= from ? iso(from) : undefined })),
  };
}

export function subscribeTracking(orderId: string, onUpdate: (u: TrackingUpdate) => void): () => void {
  const order = db.orders.find((o) => o.id === orderId);
  if (!order) return () => {};
  if (order.status !== 'in_progress') {
    // Delivered (or not yet paid): one final snapshot, no timer.
    const start = Date.parse(order.createdAt);
    const end = order.eta ? Date.parse(order.eta) : start;
    onUpdate(update(orderId, order.status === 'delivered' ? 1 : 0, start, end - start));
    return () => {};
  }
  const duration = Number(process.env.NEXT_PUBLIC_TRACKING_DURATION_MS ?? 120000);
  const start = (db.trackingStart[orderId] ??= Date.now());
  const tick = () => {
    const progress = Math.min(1, (Date.now() - start) / duration);
    if (progress === 1) {
      clearInterval(timer);
      commit({ orders: db.orders.map((o) => (o.id === orderId ? { ...o, status: 'delivered' } : o)) });
    }
    onUpdate(update(orderId, progress, start, duration));
  };
  const timer = setInterval(tick, 1000);
  tick();
  return () => clearInterval(timer);
}
