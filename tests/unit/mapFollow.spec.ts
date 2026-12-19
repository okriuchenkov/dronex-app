import { expect, test } from '@playwright/test';

import { followCamera, FOLLOW_ZOOM, isFollowing, MAP_PADDING } from '@/lib/mapFollow';

test('the camera follows only while the drone is in the air', () => {
  expect(['accepted', 'sent', 'arriving', 'delivered'].map((s) => isFollowing(s as never))).toEqual([false, true, true, false]);
});

test('following centres on the drone inside the padded area; not following leaves the route view', () => {
  expect(followCamera(true, [1, 2])).toEqual({ center: [1, 2], zoom: FOLLOW_ZOOM, padding: MAP_PADDING });
  expect(followCamera(false, [1, 2])).toBeNull();
});
