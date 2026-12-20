// Composes the demo video: the recorded screen inside an iPhone frame on a brand-colour background, captions above the phone,
// a title card and an end card. Usage: node tests/demo/compose.mjs [out-dir=test-results/demo]
// Reads <out-dir>/demo.webm and captions.json (made by tests/demo/record.ts), writes <out-dir>/dronex-demo.mp4.
// Frames and captions are drawn by Chromium (this ffmpeg has no drawtext); ffmpeg only overlays and encodes.
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from '@playwright/test';

const dir = process.argv[2] ?? 'test-results/demo';
const FFMPEG = process.env.FFMPEG ?? '/opt/homebrew/bin/ffmpeg';
const { duration, scenes } = JSON.parse(readFileSync(`${dir}/captions.json`, 'utf8'));
const W = 1080, H = 1350, BG = '#BA1B1D'; // accent from docs/design/README.md
const PHONE_H = 1000, PHONE_Y = 310; // the phone's height and top; captions fill the space above it
const css = readFileSync('tests/demo/vendor/devices.css/devices.min.css', 'utf8');
const logo = `data:image/png;base64,${readFileSync('public/logo.png').toString('base64')}`;
const font = "font-family:-apple-system,'SF Pro Display','Helvetica Neue',Arial,sans-serif;color:#fff;text-align:center";

const browser = await chromium.launch();
const shoot = async (html, path, { w, h, scale = 1, transparent = true }) => {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: scale });
  await page.setContent(html);
  await page.screenshot({ path, omitBackground: transparent });
  await page.close();
};

// 1. The frame: the 14 Pro frame of devices.css (same screen size as the iPhone 16), its screen made transparent.
const frameHtml = `<style>${css}
  html,body{margin:0;background:transparent}
  .device-screen{background:transparent!important}
  .device-frame{background:transparent!important;box-shadow:inset 0 0 4px 2px #c0b7cd,inset 0 0 0 6px #342c3f,inset 0 0 0 19px #010101!important}
  </style><div class="device device-iphone-14-pro"><div class="device-frame"><div class="device-screen" id="s"></div></div>
  <div class="device-stripe"></div><div class="device-header"></div><div class="device-sensors"></div><div class="device-btns"></div><div class="device-power"></div></div>`;
const probe = await browser.newPage({ viewport: { width: 428, height: 868 } });
await probe.setContent(frameHtml);
const screen = await probe.locator('#s').boundingBox();
await probe.close();
await shoot(frameHtml, `${dir}/frame.png`, { w: 428, h: 868, scale: 2 });
const k = PHONE_H / 868, PHONE_X = Math.round((W - 428 * k) / 2);
const sx = Math.round(PHONE_X + screen.x * k), sy = Math.round(PHONE_Y + screen.y * k);
const sw = Math.round(screen.width * k), sh = Math.round(screen.height * k);

// 2. Captions (transparent, full canvas, text in the space above the phone) and the two cards.
const text = (t, size, extra = '') => `<div style="${font};font-size:${size}px;${extra}">${t}</div>`;
const page = (body, bg = 'transparent') => `<body style="margin:0;width:${W}px;height:${H}px;background:${bg};position:relative">${body}</body>`;
const captionHtml = (c) => page(`<div style="position:absolute;left:70px;right:70px;top:0;height:${PHONE_Y - 20}px;display:flex;align-items:center;justify-content:center">
  ${text(c.replace(/&/g, '&amp;').replace(/</g, '&lt;'), 52, 'font-weight:700;line-height:1.2')}</div>`);
const card = (title, line1, line2) => page(`<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;padding:0 90px">
  <img src="${logo}" style="width:150px;height:150px;object-fit:contain">
  ${text(title, title.length > 12 ? 72 : 96, 'font-weight:800;white-space:nowrap')}${text(line1, 48, 'font-weight:600;line-height:1.25')}${text(line2, 38, 'opacity:.85')}</div>`, BG);
await shoot(card('Dronex', 'Drone parcel delivery with an AI agent that a human confirms', 'Live demo, no sign-up'), `${dir}/title.png`, { w: W, h: H, transparent: false });
await shoot(card('dronex-app.vercel.app', 'Try demo: one tap, no sign-up', 'github.com/okriuchenkov/dronex-app<br>Next.js · FastAPI · PostgreSQL · Gemini'), `${dir}/end.png`, { w: W, h: H, transparent: false });
for (const [i, s] of scenes.entries()) await shoot(captionHtml(s.caption), `${dir}/caption-${i}.png`, { w: W, h: H });
await browser.close();

// 3. ffmpeg: screen → frame → captions (each until the next scene starts), then the cards around it.
const ff = (...a) => execFileSync(FFMPEG, ['-y', '-v', 'error', ...a], { stdio: 'inherit' });
const enc = ['-an', '-c:v', 'libx264', '-preset', 'medium', '-crf', '27', '-pix_fmt', 'yuv420p', '-r', '30'];
const ends = scenes.map((s, i) => (i + 1 < scenes.length ? scenes[i + 1].start : duration + 1));
// The frame PNG is 2x: scale it to the phone's size, then overlay it on the screen.
let chain = `[1:v]fps=30,scale=${sw}:${sh}[v];[0:v][v]overlay=${sx}:${sy}:shortest=1[a0];[2:v]scale=-1:${PHONE_H}[fr];[a0][fr]overlay=${PHONE_X}:${PHONE_Y}[b0]`;
scenes.forEach((s, i) => { chain += `;[b${i}][${i + 3}:v]overlay=0:0:enable='between(t,${s.start},${ends[i]})'[b${i + 1}]`; });
ff('-f', 'lavfi', '-i', `color=c=${BG}:s=${W}x${H}:r=30`, '-i', `${dir}/demo.webm`, '-i', `${dir}/frame.png`,
  ...scenes.flatMap((_, i) => ['-i', `${dir}/caption-${i}.png`]),
  '-filter_complex', chain, '-map', `[b${scenes.length}]`, ...enc, `${dir}/main.mp4`);
for (const n of ['title', 'end']) ff('-loop', '1', '-t', '3', '-i', `${dir}/${n}.png`, ...enc, `${dir}/${n}.mp4`);
writeFileSync(`${dir}/list.txt`, ['title', 'main', 'end'].map((n) => `file '${n}.mp4'`).join('\n'));
ff('-f', 'concat', '-safe', '0', '-i', `${dir}/list.txt`, '-c', 'copy', '-movflags', '+faststart', `${dir}/dronex-demo.mp4`);
console.log(`${dir}/dronex-demo.mp4`);
