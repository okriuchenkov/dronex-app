# M5d: waiting for a drone and breakdown (mockups, #216)

Open `index.html`: 11 screens, each in dark and light at 375 px. Tokens only from `docs/design/README.md`; icons from `public/`.

## Decisions

- **Order screen, step 3:** the waiting line sits inside the existing "flight time" card, under a divider, so no new card is added. Bold sentence = what is happening; muted sentence = the time is an estimate and is fixed only at payment. It uses `role="status"`.
- **Address-change preview:** the same two sentences, under the Now/New table and above "Save address". It is shown only when the new quote's `takeoffInMinutes` says no drone is free. The table is not changed.
- **Drone name:** one muted row "Your drone / DX-03" under "Estimated time". It stays after takeoff, and is not rendered for old orders that have no drone.
- **Waiting:** inside the existing takeoff box, one sentence is added above "Takeoff in". The bar now runs from payment to takeoff. "Cancel order" and its help line stay as in M5c.
- **Breakdown:** a neutral notice (border and surface colours, the existing `alert.svg` icon, no red) with `role="status"`: what happened, the new drone, the new takeoff time and the old one. It sits above the takeoff box. It is shown after the time changes and goes away on reload (see open question 2).
- **Demo action:** a dashed box with a "DEMO" tag, one line of explanation, and a 44 px link "Simulate a breakdown". It is below everything else, so it never competes with "Cancel order". A failed request shows a line with `role="alert"`.
- **Home:** a waiting order stays in "Current activity". The chip says "Leaves 2:15 PM" instead of the arrival time, and a muted line "Waiting for a drone" is added. The card keeps the existing layout, and a long shop name wraps.

## Exact texts

| Where | Text |
|---|---|
| Order step 3 and address preview, waiting line | **All drones are busy. Takeoff in about 4 min.** / This time is an estimate. It is fixed only when you pay. |
| Same, 60 min or more | All drones are busy. Takeoff in about 1 h 5 min. (same second sentence) |
| Map, drone row | Your drone / DX-03 |
| Map, free drone | Takeoff in 0:24 / You can cancel for a full refund until the drone takes off. (as today) |
| Map, waiting | All drones are busy. Yours leaves at 2:15 PM / Takeoff in 3:42 / You can cancel for a full refund until the drone takes off. |
| Map, after a breakdown (`role="status"`) | **Drone DX-02 had a problem** / We moved your order to DX-03. New takeoff: 2:21 PM (was 2:15 PM). |
| Map, after a breakdown, no other free drone (`role="status"`) | **Drone DX-02 had a problem** / Your order will leave with the next free drone at 2:21 PM. |
| Demo box | DEMO / Demo account only. Breaks the drone assigned to this order. / Simulate a breakdown |
| Demo error (`role="alert"`) | Couldn't simulate a breakdown. Try again. |
| Home card, waiting | chip "Leaves 2:15 PM" / Waiting for a drone |

Cancel order, its dialog and its help line are unchanged.

## Components

Reuse: `TakeoffCountdown` (bar from payment to takeoff), `LiveTrackingPage`, `OrderDeliveryPage`, `AddressChange`, `ParcelCard`, `Icon`.
Add: the waiting line (shared by the order screen and the address preview), the drone row, the breakdown notice, the demo box. `ParcelCard` needs an optional second muted line.

## Decisions (owner, 2026-12-18)

1. Keep both forms: a clock time on the map ("Yours leaves at 2:15 PM") and a duration on the order screen ("about 4 min").
2. The breakdown notice is not stored: it appears when the takeoff time changes on the open map and goes away on reload.
3. If no other drone is free after a breakdown, the notice says: "Your order will leave with the next free drone at 2:21 PM."
4. The home chip shows the takeoff time ("Leaves 2:15 PM"), plus the muted line "Waiting for a drone".

Breakdowns exist only in demo accounts, which have 3 drones (DX-01 to DX-03), so the breakdown example moves the order from DX-02 to DX-03.
