// [lng, lat]: warehouse near Greenwich & Rector St → 34 Worth St. A drone flies, it doesn't follow streets:
// a few control points smoothed into a gentle S-curve (as in the design video).
const controls: [number, number][] = [
  [-74.0139, 40.7079], [-74.0128, 40.7112], [-74.0098, 40.7138], [-74.0084, 40.7166], [-74.0066, 40.7178],
];

// Catmull-Rom through every control point, `steps` samples per span. Mock-only: in M2 the backend sends the route.
export function smoothRoute(points: [number, number][], steps = 16): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [p0, p1, p2, p3] = [points[i - 1] ?? points[i], points[i], points[i + 1], points[i + 2] ?? points[i + 1]];
    for (let s = 0; s < steps; s++) {
      const t = s / steps;
      const at = (k: 0 | 1) =>
        0.5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t +
          (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t * t * t);
      out.push([at(0), at(1)]);
    }
  }
  out.push(points[points.length - 1]);
  return out;
}

export const route = smoothRoute(controls);
