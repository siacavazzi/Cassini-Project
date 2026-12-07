// A film with the 3D view beside its pictures (export.html, Export Movie > 3D view, cassiniExportView): made in the real
// Cassini OS page against a frame server, then decoded and checked:
//   1. the film is the plan's width plus one square pane (a camera's side) and the plan's height;
//   2. the 3D pane is drawn (not black), and it moves through the film (the view at each picture's own moment);
//   3. no frame of the film is the same as the frame before it (Sam, 2026-11-17: a film never repeats a frame);
//   4. once the film is made, the page's clock, play, background pause and frame loop are as they were.
// Run against a page served with its data and a frame server (a preview port on the Mac Mini, or a stand-in):
//   node web/test_export_view.mjs http://127.0.0.1:8765/ 2005-02-17T03:00:00 2005-02-17T04:00:00 [N|W|NW] [film.mp4]
// (the address may carry its own query, ?frames=...; SIZE=1024 for 1024 px a camera, VIEW=cassini for the free camera)
// CHANNEL=chrome uses the installed Chrome (Playwright's own Chromium may encode VP9 rather than H.264).
// VENDOR=<folder with three.min.js, OrbitControls.js, GLTFLoader.js, mp4-muxer.mjs> serves jsDelivr's files from there
// (a machine that cannot reach jsDelivr).
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");

const [url, from, until, cams = "N", keep] = process.argv.slice(2);
if (!url || !from || !until) { console.error("usage: node web/test_export_view.mjs URL FROM UNTIL [N|W|NW] [film.mp4]"); process.exit(2); }
const fail = m => { console.error("FAIL: " + m); process.exitCode = 1; };

const browser = await chromium.launch({ ...(process.env.CHANNEL ? { channel: process.env.CHANNEL } : {}), args: ["--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"] });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
if (process.env.VENDOR) {
  await page.route(/cdn\.jsdelivr\.net/, r => r.fulfill({ path: path.join(process.env.VENDOR, path.basename(new URL(r.request().url()).pathname)), contentType: "text/javascript" }));
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
}
const errors = [];
page.on("pageerror", e => errors.push(e.message));
const open = new URL(url);
for (const [k, v] of [["t", from], ["play", "0"], ["view", process.env.VIEW || "follow"]]) open.searchParams.set(k, v);
await page.goto(open.href, { waitUntil: "load" });
await page.waitForFunction(() => { try { return catalog && document.getElementById("loading").hidden; } catch (e) { return false; } }, null, { timeout: 180000 });
await page.waitForTimeout(2000);
const before = await page.evaluate(([from, until, cams, size]) => {
  document.getElementById("welcome")?.remove();
  cassiniSettings.set("export.view", true); cassiniSettings.set("export.adaptive", true); cassiniSettings.set("export.size", size);
  cassiniExport.open(); cassiniExport.mark(utcToEt(from), utcToEt(until));
  document.querySelector(`#excams button[data-v="${cams}"]`).click();
  return { et: state.et, playing: state.playing, frame: String(cassiniPerf.frame), keep: window.cassiniAway ? cassiniAway.keepRunning : null };
}, [from, until, cams, +(process.env.SIZE || 512)]);
await page.waitForFunction(() => !document.getElementById("exgo").disabled, null, { timeout: 120000 });
console.log("plan:", await page.textContent("#exsum"));
const t0 = Date.now();
await page.evaluate(() => document.getElementById("exgo").click());
await page.waitForFunction(() => /^(Done|Failed)|cannot/.test(document.getElementById("exstate").textContent), null, { timeout: 1800000 });
const state = await page.textContent("#exstate");
console.log("export:", state, `(${((Date.now() - t0) / 1000).toFixed(1)} s)`);
if (!/^Done/.test(state)) { fail(state); await browser.close(); process.exit(); }
const { plan, made, after } = await page.evaluate(() => ({ plan: (({ width, height, count }) => ({ width, height, count }))(cassiniExport.state.plan), made: cassiniExport.state.made,
  after: { et: state.et, playing: state.playing, frame: String(cassiniPerf.frame), keep: window.cassiniAway ? cassiniAway.keepRunning : null } }));
const b64 = await page.evaluate(async () => {
  const b = new Uint8Array(await (await fetch(document.getElementById("exdl").href)).arrayBuffer());
  let s = ""; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return btoa(s);
});
await browser.close();

const dir = fs.mkdtempSync(path.join(os.tmpdir(), "cassini-test-")), film = keep || path.join(dir, "film.mp4");
try {
  fs.writeFileSync(film, Buffer.from(b64, "base64"));
  // 1. the size
  const pane = plan.width / cams.length;
  console.log(`film ${made.width}x${made.height}, ${plan.count} pictures, ${made.frames} steps, ${(made.bytes / 1048576).toFixed(2)} MB`);
  if (!made.view) fail("the film was made without the 3D view");
  if (made.width !== plan.width + pane || made.height !== plan.height) fail(`film ${made.width}x${made.height}, wanted ${plan.width + pane}x${plan.height}`);
  // every frame, decoded small (RGB, a quarter of the size)
  const w = made.width / 4, h = made.height / 4;
  const raw = spawnSync("ffmpeg", ["-v", "error", "-i", film, "-vf", `scale=${w}:${h}`, "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], { maxBuffer: 1 << 30 }).stdout;
  const n = raw.length / (w * h * 3), at = k => raw.subarray(k * w * h * 3, (k + 1) * w * h * 3);
  console.log(`${n} frames in the film`);
  // 2. the 3D pane: drawn, and moving
  const paneMean = f => { let s = 0, c = 0; for (let y = 0; y < pane / 4; y++) for (let x = plan.width / 4; x < w; x++) { const i = 3 * (y * w + x); s += f[i] + f[i + 1] + f[i + 2]; c += 3; } return s / c; };
  const paneDiff = (a, b) => { let s = 0, c = 0; for (let y = 0; y < pane / 4; y++) for (let x = plan.width / 4; x < w; x++) { const i = 3 * (y * w + x); s += Math.abs(a[i] - b[i]); c++; } return s / c; };
  const m0 = paneMean(at(0));
  if (!(m0 > 1)) fail(`the 3D pane is black (mean ${m0.toFixed(2)})`);
  let moved = 0; for (let k = 1; k < n; k++) if (paneDiff(at(k - 1), at(k)) > 0.05) moved++;
  console.log(`3D pane: mean ${m0.toFixed(1)}, changes in ${moved} of ${n - 1} frames`);
  if (n > 2 && !moved) fail("the 3D pane never changes");
  // each view drawn at its picture's own moment (not where the page's clock could go), and the moments move with the film
  console.log(`3D view: ${made.views} views drawn, worst ${made.viewOff.toFixed(1)} s off their pictures' moments, spanning ${made.viewSpan.toFixed(0)} s`);
  if (!(made.viewOff <= 1)) fail(`a 3D view was drawn ${made.viewOff.toFixed(0)} s away from its picture's moment`);
  if (made.views > 1 && !(made.viewSpan > 0)) fail("every 3D view was drawn at the same moment");
  // 3. no repeated frame (as decoded: the encoder's noise aside, the same frame twice differs by nothing)
  for (let k = 1; k < n; k++) {
    const a = at(k - 1), b = at(k); let d = 0; for (let i = 0; i < a.length; i++) d = Math.max(d, Math.abs(a[i] - b[i]));
    if (d <= 2) fail(`frame ${k} repeats frame ${k - 1}`);
  }
  // 4. the page as it was
  for (const k of ["et", "playing", "frame", "keep"]) if (before[k] !== after[k]) fail(`page ${k} not given back: ${before[k]} -> ${after[k]}`);
  if (errors.length) fail(`page errors: ${errors.slice(0, 3).join(" | ")}`);
  if (!process.exitCode) console.log("ok");
} finally {
  fs.rmSync(dir, { recursive: true, force: true });
}
