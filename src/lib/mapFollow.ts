import type { Stage } from '@/api/types';

// The space between the top and bottom overlays of the tracking screen: the whole-route view and the follow
// camera both centre in it.
export const MAP_PADDING = { top: 200, bottom: 230, left: 60, right: 60 };
export const FOLLOW_ZOOM = 15; // street level: a few blocks around the drone

// The camera follows the drone only while it is in the air; before takeoff and after delivery the whole route is shown.
export const isFollowing = (stage: Stage) => stage === 'sent' || stage === 'arriving';

// What the camera should do for one frame: centre on the drone, or null = leave it on the whole-route view.
export const followCamera = (follow: boolean, drone: [number, number]) =>
  follow ? { center: drone, zoom: FOLLOW_ZOOM, padding: MAP_PADDING } : null;
