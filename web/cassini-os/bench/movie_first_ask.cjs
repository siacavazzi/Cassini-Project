// A frame of a movie pass must go up as its movie picture the first time the window asks about it, never as the plain
// frame or the colour set first. On the public site it did not, for every pass whose steady table says the server draws
// it whole ({"local": false}: feature tracks, spoke movies, views that follow their frames; 757 passes, 57,174 frames
// on the 93958f7 cache): steady-local.html placed() answered undefined on the first ask about each frame even when the
// pass's answer was in, so the camera window (head-quiet.html playsMovie) took that frame for a still and put up the
// plain frame (it fills the window) and the colour composite before the movie frame (the frame small in the pass's
// view). Sam saw the narrow-angle camera flip between zoomed in and zoomed out at 2013-05-03T20:07:31 (188SA FEATRAK001),
// 2026-12-12. Playing, it shows only when the page is busy (the look-ahead usually asks first); jumping into the pass,
// it shows every time, so this check jumps.
//
// For each pass (any frame id of it), against a running public build (BASE, e.g. a frame server run with --public
// --site DIR): opens the pass in movie mode, paused, then moves the clock to JUMPS frames spread over the pass, and
// fails on (a) any picture the pass's camera window puts up that is not a movie picture (/frames/movie/), or
// (b) cassiniSteadyLocal.placed() answering undefined for a frame of the pass once the pass's answer is in.
//   npm i playwright-core
//   node movie_first_ask.cjs BASE [FRAME_ID ...]     exits 1 on either defect
//   default passes: 188SA FEATRAK001 NAC (Sam's), 191SA FEATRAK001 WAC, 072RI SPKHRLPDF001 NAC spokes (2,280 frames)
//   JUMPS=8 (frames per pass)  WAIT=2500 (ms after each jump)  CHANNEL=chrome  SOFTWARE=1 (SwiftShader)
const { chromium } = require("playwright-core");
const env = process.env;
const [base0, ...ids0] = process.argv.slice(2);
if (!base0) { console.error("usage: node movie_first_ask.cjs BASE [FRAME_ID ...]"); process.exit(2); }
const base = base0.replace(/\/$/, "");
const IDS = ids0.length ? ids0 : ["N1746306158_1", "W1749070557_1", "N1592137032_1"];
const JUMPS = +(env.JUMPS || 8), WAIT = +(env.WAIT || 2500);
const kindOf = u => (u.includes("/frames/movie/") ? "movie" : u.includes("/processed/") ? "plain" : u.includes("color.webp") ? "colour" : u.startsWith("blob:") ? "drawn" : "other");

(async () => {
  const args = ["--ignore-gpu-blocklist"];
  if (env.SOFTWARE) args.push("--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader");
  const br = await chromium.launch({ channel: env.CHANNEL || undefined, executablePath: env.EXE || undefined, args });
  let bad = 0;
  for (const id of IDS) {
    const pass = await (await fetch(`${base}/frames/movie/${id}.json`)).json();
    if (!pass.movie) { console.log(`SKIP ${id}: ${pass.observation} is not a movie pass`); continue; }
    const cam = id[0], fr = pass.frames, step = Math.max(1, Math.floor(fr.length / (JUMPS + 1)));
    const picks = Array.from({ length: Math.min(JUMPS, fr.length) }, (_, i) => fr[Math.min(fr.length - 1, (i + 1) * step)]);
    const ctx = await br.newContext({ viewport: { width: 1600, height: 1000 } });
    const page = await ctx.newPage();
    await page.addInitScript(() => { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 })); });
    const t0 = new Date((fr[0][1] - 20) * 1000).toISOString().slice(0, 19);
    await page.goto(`${base}/?t=${t0}&view=follow&movie=1&play=0&welcome=0&tour=0`);
    await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 180000, polling: 200 });
    await page.waitForTimeout(8000);
    await page.evaluate(cam => {
      window.__ups = [];
      new MutationObserver(ms => { for (const m of ms) { const el = m.target; if (!el.classList || !el.classList.contains("shot")) continue;
        const card = el.closest("[data-cam]"); if (card && card.dataset.cam === cam) window.__ups.push(el.dataset.src || el.src); } })
        .observe(document.body, { subtree: true, attributes: true, attributeFilter: ["src"] });
    }, cam);
    const fails = [];
    for (const [fid, sec] of picks) {
      const n0 = await page.evaluate(() => window.__ups.length);
      await page.evaluate(ms => setTime(utcToEt(new Date(ms).toISOString()) + 1), sec * 1000);
      await page.waitForTimeout(WAIT);
      const ups = (await page.evaluate(() => window.__ups)).slice(n0).map(u => u.replace(/^https?:\/\/[^/]*/, ""));
      const kinds = ups.map(kindOf), wrong = kinds.filter(k => k !== "movie" && k !== "drawn");
      if (wrong.length) fails.push(`${fid}: put up ${kinds.join(", ")}`);
    }
    // (b) the pass's answer is in by now: a frame not asked about yet must get a definite answer on its first ask
    const unknown = await page.evaluate(ids => ids.filter(i => window.cassiniSteadyLocal.placed(window.cassiniFrames, i) === undefined).length,
      fr.filter((_, i) => i % 7 === 3).map(f => f[0]));
    if (unknown) fails.push(`placed() answered undefined for ${unknown} frames of the pass after its answer was in`);
    console.log(`${fails.length ? "FAIL" : "ok  "} ${pass.observation} ${cam} pass ${pass.pass} (${fr.length} frames, ${picks.length} jumps)`);
    for (const f of fails) console.log(`     ${f}`);
    bad += fails.length;
    await ctx.close();
  }
  await br.close();
  process.exit(bad ? 1 : 0);
})();
