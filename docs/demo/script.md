# Demo video script

## The published video

The video in the README (98 s, 1080x1350) was recorded by the owner by hand on production (Chrome device mode, 375 px,
dark theme, a fresh "Try demo" account) and then edited: an iPhone frame on a red (`accent`) background, eased zooms on the
important parts, a ripple on every tap, English captions above the phone and quiet background music. Waiting for the model
and typing are sped up 5 to 8 times. The mp4 is not in the repository: it is a GitHub attachment that the README links to.

| # | Screen | Caption |
|---|---|---|
| 0 | Title card | Dronex: drone parcel delivery with an AI agent that a human confirms |
| 1 | Sign in, "Try demo", home | One tap on "Try demo": a fresh account with its own orders and drones |
| 2 | Catalog, search "Parace" | One catalog for many shops |
| 3 | Paracetamol: three pharmacies with price, flight time and "N left"; add 2 to the cart | Every shop shows its price, flight time and real stock |
| 4 | Cart, delivery address, price and flight time, Confirm | Checkout: address, delivery price and flight time |
| 5 | Pay by the saved demo card | Pay with a saved card (test mode, nothing is charged) |
| 6 | Live tracking: the drone and "Takeoff in 0:22" | A drone and a takeoff slot are fixed at payment |
| 7 | Assistant: "Where is my parcel ...?", streamed answer, "Open live map" | The AI assistant answers from live order data via backend tools |
| 8 | Assistant: "What do the rules say about refunds?", answer with "From the rules: ..." | Rules questions: RAG over the delivery rules, with the source |
| 9 | Assistant: "Change address of my unpaid order to 26 Wall St", card, "Change address" | The agent only proposes. You confirm with a button |
| 10 | Assistant: "What is the status of my order with paracetamol?" | Ask in plain words: the agent finds the right order |
| 11 | Live map: the drone on its route, ETA | Live map: the server flies the drone, WebSocket streams the position |
| 12 | Assistant: "cancel American Eagle order", card, "Cancel order", home "All paid" | Cancel by chat: one card, one confirmation, nothing charged |
| 13 | End card | dronex-app.vercel.app |

## The scripted take

An earlier take was recorded by a script; it can still be re-run.

The video: 60 to 90 s, readable without sound, English captions. The screen is recorded by Playwright from a local run
(`tests/demo/record.ts`, config `playwright.demo.config.ts`), then composed with ffmpeg (`tests/demo/compose.mjs`) into an
iPhone frame on a red (`accent`) background, with captions above the phone. The mp4 is not in the repository: the owner
uploads it as a GitHub attachment and the README links to it.

### Take

```
PW_DEMO_PORT=3000 npm run demo:record # real model (GEMINI_API_KEY from the backend env file) and the Mapbox map
DEMO_MODEL=test npm run demo:record # dry run: the scripted model, no Gemini call
```

- Output: `test-results/demo/dronex-demo.mp4` (plus `demo.webm`, `captions.json`; the folder is gitignored).
- Own database `dronex_demo_<h>` (dropped after the run), own ports 3050 (web) and 4050 (API); `PW_DEMO_PORT` moves them.
- `NEXT_PUBLIC_MAPBOX_TOKEN` is read by Next from `.env.local` of the checkout that runs it (a fresh worktree has none).
- The local Mapbox token allows only `http://localhost:3000`: on any other port every tile gets 403 and the map shows "Map is unavailable" (the run log prints `[http] 403 https://api.mapbox.com/...`). So a real take runs on 3000 (API on 4000), with nothing else listening there.
- `ffmpeg` is `/opt/homebrew/bin/ffmpeg` unless `FFMPEG` names another.
- Mono, Langfuse and real mail are off. Payment is by the demo account's saved card.
- A take uses about 12 to 20 Gemini requests.
- `FLIGHT_SCALE=1`: the demo account's parcel in the air has already met a headwind, and the second order waits for a drone for minutes.

### Scenes

Times are the plan; the real ones are written to `captions.json` on every run.

| # | s | Screen | Caption |
|---|---|---|---|
| 0 | 3 | Title card | Dronex: drone parcel delivery with an AI agent that a human confirms |
| 1 | 7 | Welcome, "Try demo", home | One tap: a demo account with its own orders, drones and shop shelves |
| 2 | 12 | Catalog: search "paracetamol", 3 pharmacies with prices and "N left", add to cart | Real stock per shop, computed from orders |
| 3 | 10 | Live map of the delayed parcel: the headwind row, "Estimated time moved from" | The server drives the flight; WebSocket pushes position and ETA |
| 4 | 12 | Assistant: "Where is my parcel and why is it late?", streamed answer, "Open live map" | Answers come from backend tools; the model never computes an ETA |
| 5 | 10 | Assistant: "What do the rules say about refunds?", "From the rules: ..." | RAG over the delivery rules (pgvector + full text) |
| 6 | 12 | Assistant: "Change the address of my unpaid order to 26 Wall St", card with the new total, Confirm | The model only proposes; the server checks, the button acts |
| 7 | 10 | Pay two orders; the second waits: drone name and takeoff time | A limited fleet: a drone and a takeoff slot fixed at payment |
| 8 | 9 | Assistant: "Cancel orders <first> and <second>" (the two just paid), one card, Confirm | Several orders, one confirmation, run once |
| 9 | 3 | End card | dronex-app.vercel.app |

Shortcuts the script takes, not visible in the video:

- Scene 7: the second order is created through the API from the cart of scene 2 (the call the checkout screen makes); both payments are by clicks.
- Scene 8: before the question both paid orders get a takeoff 10 and 20 minutes ahead in the demo database, because the 30 s hold of the first payment would be over by then.

### Checks of a take

- Only generated demo data: the account is `demo-<uuid>@demo.dronex.invalid`, and the e-mail is not shown on any scene.
- No keys on screen: none is shown by the app, the Mapbox token is not in the page text.
- The video is understandable without sound: every scene has a caption.
