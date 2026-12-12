// display_audit.cjs: what the camera windows of the public page put up, against what the cache holds.
// Jumps the paused clock through each pass of a sample (sample.py: plain stills, colour sets, mosaics, mosaic movies,
// movie passes drawn here or by the server, Sam's known moments), in still mode and movie mode, and records per camera
// window every picture that went up (src / dataset.src in order, with its natural size once loaded), the kind tag,
// caption and well message it ended on, every /frames/ response with its status, and console errors.
// Model: bench/movie_first_ask.cjs (PR 729). Findings are worked out afterwards by analyse.py from the JSON lines.
//   node display_audit.cjs BASE sample.json out.jsonl [--page index.html] [--modes still,movie] [--workers 4]
//        [--jumps 5] [--wait 3000] [--only i,j] [--phone] [--play 60,600,3600] [--export]
// --page replaces only the top-level document with a local build (public-release), everything else from BASE.
// --play: per pass, play at each speed ~PLAYSEC s from the pass start, then scrub back and forward and toggle movie
// mode, then compare what the windows end on with a fresh page jumped to the same time.
const { chromium, devices } = require("playwright-core");
const fs = require("fs");
const argv = process.argv.slice(2), pos = [], opt = {};
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) { const k = argv[i].slice(2); opt[k] = (argv[i + 1] && !argv[i + 1].startsWith("--")) ? argv[++i] : "1"; } else pos.push(argv[i]); }
const [base0, sampleF, outF] = pos;
const base = base0.replace(/\/$/, "");
const sample = JSON.parse(fs.readFileSync(sampleF));
const MODES = (opt.modes || "still,movie").split(","), WORKERS = +(opt.workers || 4), JUMPS = +(opt.jumps || 5), WAIT = +(opt.wait || 3000);
const PAGE = opt.page ? fs.readFileSync(opt.page) : null;
const PLAY = opt.play ? opt.play.split(",").map(Number) : null, PLAYSEC = +(opt.playsec || 20);
const only = opt.only ? new Set(opt.only.split(",").map(Number)) : null;
const out = fs.createWriteStream(outF, { flags: "a" });
const done = new Set();
try { for (const l of fs.readFileSync(outF, "utf8").split("\n")) if (l) { const r = JSON.parse(l); done.add(`${r.i}|${r.mode}|${r.run}`); } } catch (e) {}

const strip = u => (u || "").replace(/^https?:\/\/[^/]*/, "");
async function openPage(br, t0, mode) {
  const ctx = await br.newContext(opt.phone ? { ...devices["iPhone 13"] } : { viewport: { width: 1600, height: 1000 } });
  const page = await ctx.newPage();
  const net = [], errs = [];
  page.on("response", r => { const u = strip(r.url()); if (u.startsWith("/frames/")) net.push({ t: Date.now(), s: r.status(), u }); });
  page.on("requestfailed", r => { const u = strip(r.url()); if (u.startsWith("/frames/")) net.push({ t: Date.now(), s: -1, u, why: (r.failure() || {}).errorText }); });
  page.on("console", m => { if (m.type() === "error") errs.push(m.text().slice(0, 300)); });
  page.on("pageerror", e => errs.push("pageerror: " + String(e).slice(0, 300)));
  if (PAGE) await page.route(u => { const x = new URL(u); return x.pathname === "/" || x.pathname === "/index.html"; },
    r => r.request().resourceType() === "document" ? r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: PAGE }) : r.continue());
  await page.addInitScript(() => {
    localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 }));
    // every picture a camera window puts up, in order, and its natural size once loaded
    window.__ups = [];
    const camOf = el => { const c = el.closest && el.closest("[data-cam]"); return c ? c.dataset.cam : null; };
    const start = () => {
      new MutationObserver(ms => { for (const m of ms) { const el = m.target; if (!el.classList || !el.classList.contains("shot")) continue;
        const cam = camOf(el); if (!cam) continue;
        window.__ups.push({ t: performance.now(), cam, a: m.attributeName, src: el.getAttribute("src"), dsrc: el.dataset.src || null, ts: window.__ts || null }); } })
        .observe(document.documentElement, { subtree: true, attributes: true, attributeFilter: ["src", "data-src"] });
      document.addEventListener("load", e => { const el = e.target; if (!el.classList || !el.classList.contains("shot")) return; const cam = camOf(el); if (!cam) return;
        window.__ups.push({ t: performance.now(), cam, a: "load", src: el.getAttribute("src"), dsrc: el.dataset.src || null, w: el.naturalWidth, h: el.naturalHeight, ts: window.__ts || null }); }, true);
    };
    // what is on screen at each animation frame: a picture counts as shown once a frame is drawn with it loaded
    const last = {};
    const tick = () => { for (const el of document.querySelectorAll("[data-cam] img.shot")) { const cam = camOf(el); const s = el.getAttribute("src");
        const key = cam + (el.closest(".win") ? el.closest(".win").id || "" : "");
        if (el.complete && el.naturalWidth && s && last[key] !== s) { last[key] = s; window.__ups.push({ t: performance.now(), cam, a: "paint", src: s, dsrc: el.dataset.src || null, w: el.naturalWidth, h: el.naturalHeight, ts: window.__ts || null }); } }
      requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
    if (document.documentElement) start(); else document.addEventListener("DOMContentLoaded", start);
  });
  const q = `?t=${t0}&view=follow&play=0&welcome=0&tour=0${mode === "movie" ? "&movie=1" : ""}`;
  await page.goto(`${base}/${q}`, { timeout: 120000 });
  await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 240000, polling: 250 });
  await page.waitForTimeout(6000);
  return { ctx, page, net, errs };
}
// what each camera window shows now
const snap = page => page.evaluate(() => [...document.querySelectorAll("[data-cam]")].filter(c => c.querySelector("img.shot")).map(c => {
  const img = c.querySelector("img.shot"), well = c.querySelector(".well"), msg = c.querySelector(".wellmsg"), win = c.closest(".win") || c;
  const vis = el => !!el && getComputedStyle(el).display !== "none" && getComputedStyle(el).visibility !== "hidden" && +getComputedStyle(el).opacity > 0.05;
  return { cam: c.dataset.cam, src: img.getAttribute("src"), dsrc: img.dataset.src || null, w: img.naturalWidth, h: img.naturalHeight, complete: img.complete,
    report: img.dataset.report || null, kind: (c.querySelector(".kindtag") || {}).textContent || "", cap: (c.querySelector(".shottag") || {}).textContent || "",
    msg: msg ? msg.textContent.trim() : "", msgVis: vis(msg), imgVis: vis(img), well: well ? well.className : "",
    winVis: vis(win) && win.getBoundingClientRect().width > 20, title: ((win.querySelector(".title, .wtitle, header") || {}).textContent || "").trim().slice(0, 80) };
}));
const isoOfEt = et => new Date((et + 946727935.816) * 1000).toISOString().slice(0, 19);

async function runPass(br, i, r, mode) {
  const n = r.ids.length, step = Math.max(1, n / (JUMPS + 1));
  let picks = n <= JUMPS ? r.ids.map((_, j) => j) : Array.from({ length: JUMPS }, (_, j) => Math.min(n - 1, Math.round((j + 1) * step)));
  picks = [...new Set(picks)];
  const t0 = isoOfEt(r.et[0] - 30);
  const rec = { i, run: "jump", mode, pass: r.pass_, strat: r.strat, kind: r.kind, local: r.local, label: r.label, obs: r.obs, cam: r.cam, n, year: r.year, jumps: [] };
  let P;
  try {
    P = await openPage(br, t0, mode);
    const { page } = P;
    rec.build = await page.evaluate(() => ({ pub: window.cassiniPublic === true, ver: window.cassiniVersion && window.cassiniVersion.page || null, movieOn: !!(window.cassiniMovie && window.cassiniMovie.on) }));
    rec.open = await snap(page);
    for (const j of picks) {
      const id = r.ids[j], et = r.et[j];
      await page.evaluate(([et, id]) => { window.__ts = id; setTime(et + 1); }, [et, id]);
      await page.waitForTimeout(WAIT);
      rec.jumps.push({ j, id, et, iso: isoOfEt(et), shows: await snap(page), href: await page.evaluate(() => window.cassiniLink ? window.cassiniLink.href() : location.href) });
    }
    // later settle: anything still changing?
    await page.waitForTimeout(3000);
    rec.final = await snap(page);
    rec.ups = await page.evaluate(() => window.__ups);
    rec.net = P.net; rec.errs = P.errs;
  } catch (e) { rec.error = String(e).slice(0, 400); if (P) { rec.net = P.net; rec.errs = P.errs; } }
  if (P) await P.ctx.close().catch(() => {});
  return rec;
}

async function runPlay(br, i, r) {
  // play through the pass at each speed, then scrub back/forward, toggle movie mode; compare with a fresh jump
  const rec = { i, run: "play", mode: "movie", pass: r.pass_, strat: r.strat, kind: r.kind, local: r.local, label: r.label, obs: r.obs, cam: r.cam, n: r.ids.length, year: r.year, legs: [] };
  let P;
  try {
    P = await openPage(br, isoOfEt(r.et[0] - 30), "still");
    const { page } = P;
    for (const sp of [...PLAY, "movie"]) {
      const n0 = await page.evaluate(() => window.__ups.length);
      await page.evaluate(([et, sp]) => { window.__ts = "play" + sp; setPlaying(false); setTime(et - 5);
        if (sp === "movie") { window.cassiniMovie.start(); } else { if (window.cassiniMovie.on) window.cassiniMovie.stop(); setSpeed(sp); }
        setPlaying(true); }, [r.et[0], sp]);
      await page.waitForTimeout(PLAYSEC * 1000);
      await page.evaluate(() => setPlaying(false));
      const ups = (await page.evaluate(() => window.__ups)).slice(n0);
      rec.legs.push({ speed: sp, ups, shows: await snap(page), et: await page.evaluate(() => state.et).catch(() => null) });
    }
    // scrub: back to 1/4, forward to 3/4, movie off then on
    const q1 = Math.floor(r.ids.length / 4), q3 = Math.floor(3 * r.ids.length / 4);
    const marks = [];
    for (const [lab, j] of [["back", q1], ["fwd", q3]]) {
      await page.evaluate(([et, lab]) => { window.__ts = lab; setTime(et + 1); }, [r.et[j], lab]); await page.waitForTimeout(WAIT);
      marks.push({ lab, j, id: r.ids[j], shows: await snap(page) });
    }
    await page.evaluate(() => { window.__ts = "movieoff"; window.cassiniMovie && window.cassiniMovie.stop && window.cassiniMovie.stop(); }); await page.waitForTimeout(WAIT);
    marks.push({ lab: "movieoff", j: q3, id: r.ids[q3], shows: await snap(page) });
    await page.evaluate(() => { window.__ts = "movieon"; window.cassiniMovie && window.cassiniMovie.start && window.cassiniMovie.start(); }); await page.waitForTimeout(WAIT + 2000);
    marks.push({ lab: "movieon", j: q3, id: r.ids[q3], shows: await snap(page) });
    rec.marks = marks; rec.ups = await page.evaluate(() => window.__ups); rec.net = P.net; rec.errs = P.errs;
    await P.ctx.close(); P = null;
    // fresh page at the same time, movie mode
    const F = await openPage(br, isoOfEt(r.et[q3] + 1), "movie");
    await F.page.evaluate(et => setTime(et + 1), r.et[q3]); await F.page.waitForTimeout(WAIT + 2000);
    rec.fresh = await snap(F.page); rec.freshNet = F.net;
    await F.ctx.close();
  } catch (e) { rec.error = String(e).slice(0, 400); if (P) { rec.net = P.net; rec.errs = P.errs; } }
  if (P) await P.ctx.close().catch(() => {});
  return rec;
}

(async () => {
  const br = await chromium.launch({ channel: opt.channel || "chrome", args: ["--ignore-gpu-blocklist", "--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks", "--disable-renderer-backgrounding", "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows"] });
  const jobs = [];
  sample.forEach((r, i) => { if (only && !only.has(i)) return;
    if (PLAY) { if (!done.has(`${i}|movie|play`)) jobs.push(() => runPlay(br, i, r)); }
    else for (const m of MODES) if (!done.has(`${i}|${m}|jump`)) jobs.push(() => runPass(br, i, r, m)); });
  let k = 0, fin = 0;
  const t0 = Date.now();
  await Promise.all(Array.from({ length: WORKERS }, async () => {
    while (k < jobs.length) { const job = jobs[k++]; const rec = await job(); out.write(JSON.stringify(rec) + "\n"); fin++;
      console.log(`${fin}/${jobs.length} ${((Date.now() - t0) / 60000).toFixed(1)} min  #${rec.i} ${rec.mode} ${rec.strat} ${rec.obs}${rec.error ? "  ERROR " + rec.error.slice(0, 100) : ""}`); }
  }));
  out.end(); await br.close();
})();
