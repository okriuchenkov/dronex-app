'use client';

import type { LngLatBounds, Map as MapboxMap } from 'mapbox-gl';
import { useCallback, useEffect, useRef, useState } from 'react';

import { followCamera, MAP_PADDING } from '@/lib/mapFollow';
import type { Theme } from '@/lib/theme';

import s from './TrackingMap.module.css';

interface TrackingMapProps {
  route: [number, number][];
  position: [number, number];
  theme: Theme;
  follow: boolean; // the drone is in the air: keep it in the centre of the visible area
}

const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;
const GLIDE_MS = 2000; // = the tracking update interval (src/api/tracking.ts)

const marker = (className: string) => {
  const el = document.createElement('div');
  el.className = className;
  el.setAttribute('aria-hidden', 'true');
  return el;
};

// Display only: no controls, no gestures. mapbox-gl is downloaded only with a token; without one (CI, fresh
// clone) or when the map fails to start (bad token, no network) a placeholder of the same size.
export default function TrackingMap({ route, position, theme, follow }: TrackingMapProps) {
  const box = useRef<HTMLDivElement>(null);
  const droneEl = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapboxMap>(null);
  const shown = useRef(position); // where the drone is drawn right now
  const following = useRef(follow);
  const boundsRef = useRef<LngLatBounds>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  // The drone is our own element over the map, not a mapboxgl.Marker: a Marker snaps to whole pixels and only
  // moves when the (static) map repaints, which made the slow flight jerky. Here: sub-pixel, every frame.
  const place = useCallback((ll: [number, number]) => {
    shown.current = ll;
    const m = mapRef.current;
    if (!m || !droneEl.current) return;
    // Same frame as the drone: jumpTo (no easing) then project, so the drone never drifts against the map
    const cam = followCamera(following.current, ll);
    if (cam) m.jumpTo(cam);
    const p = m.project(ll);
    droneEl.current.style.transform = `translate(${p.x}px, ${p.y}px)`;
  }, []);

  // Positions arrive about every 2 s; glide between them instead of jumping.
  // ponytail: straight line between two fixes, fine while a fix is a small step along the route.
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { place(position); return; }
    const from = shown.current;
    const start = performance.now();
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / GLIDE_MS);
      place([from[0] + (position[0] - from[0]) * t, from[1] + (position[1] - from[1]) * t]);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [position, place]);

  // The follow itself runs in place(); here: start it at once, or go back to the whole-route view when the flight is over
  useEffect(() => {
    following.current = follow;
    const m = mapRef.current;
    if (!ready || !m) return;
    if (follow) place(shown.current);
    else if (boundsRef.current) m.fitBounds(boundsRef.current, { padding: MAP_PADDING, animate: false });
  }, [follow, ready, place]);

  useEffect(() => {
    const el = box.current;
    if (!token || !el) return;
    let alive = true;
    let cleanup = () => {};
    Promise.all([import('mapbox-gl'), import('mapbox-gl/dist/mapbox-gl.css')]).then(([{ default: mapboxgl }]) => {
      if (!alive) return;
      mapboxgl.accessToken = token;
      const bounds = route.reduce((b, p) => b.extend(p), new mapboxgl.LngLatBounds(route[0], route[0]));
      boundsRef.current = bounds;
      const m = new mapboxgl.Map({
        container: el,
        style: `mapbox://styles/mapbox/${theme}-v11`,
        interactive: false,
        bounds,
        fitBoundsOptions: { padding: MAP_PADDING },
      });
      // paint takes a real colour, not var(): read the token from the page
      const accent = getComputedStyle(el).getPropertyValue('--color-accent').trim();
      let loaded = false;
      m.on('load', () => {
        loaded = true;
        m.addSource('route', { type: 'geojson', data: { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: route } } });
        m.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': accent, 'line-width': 4 } });
        mapRef.current = m;
        place(shown.current);
        setReady(true);
      });
      m.on('resize', () => place(shown.current));
      // Before 'load' an error means no map at all (401 token, style unreachable); later ones are single tiles.
      m.on('error', () => {
        if (loaded || !alive) return;
        alive = false;
        cleanup = () => {};
        m.remove();
        setFailed(true);
      });
      new mapboxgl.Marker({ element: marker(s.origin) }).setLngLat(route[0]).addTo(m);
      new mapboxgl.Marker({ element: marker(s.home) }).setLngLat(route[route.length - 1]).addTo(m);
      cleanup = () => m.remove();
    }, () => alive && setFailed(true));
    return () => {
      alive = false;
      mapRef.current = null;
      setReady(false);
      cleanup();
    };
  }, [route, theme, place]);

  if (!token || failed) return <div className={s.fallback}>Map is unavailable</div>;
  // mapbox-gl.css arrives later and sets `.mapboxgl-map { position: relative }`, so the container sits inside the
  // absolutely positioned box instead of being it.
  return (
    <div className={s.map}>
      <div ref={box} className={s.canvas} role="img" aria-label="Map with the drone's route" />
      <div ref={droneEl} className={s.drone} hidden={!ready} aria-hidden="true" />
    </div>
  );
}
