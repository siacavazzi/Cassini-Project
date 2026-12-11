// Cost-pass recorder: plays realistic viewer sessions on a Cassini OS site and records every request the page makes,
// with Chrome's own word (DevTools protocol) on whether it went to the network or came from the browser's cache.
// Only network requests reach Cloudflare and are billed; cache hits are counted apart.
//   node rec.mjs --site URL --out DIR [--sessions A,B] [--minutes 2] [--wt WORKTREE] [--headed]
// Access: CF_ACCESS_CLIENT_ID / CF_ACCESS_CLIENT_SECRET env (service token) are sent when set; else the site must be open
// to this machine.
import fs from "node:fs";
import path from "node:path";

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => {
  if (a.startsWith("--")) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith("--") ? all[i + 1] : "1"]);
  return acc;
}, []));
const site = args.site.replace(/\/$/, "");
const out = args.out;
const minutes = +(args.minutes || 2);
const wt = args.wt || path.join(process.env.HOME, "claude-scratch/cf-cost/wt");
const { chromium } = await import(path.join(wt, "web/worker/node_modules/playwright/index.mjs")).catch(() => import("playwright"));
fs.mkdirSync(out, { recursive: true });

// the slices staging publishes, so every session plays something that is there
async function spans(page) {
  return page.evaluate(async s => { try { const r = await fetch(`${s}/frames/slices.json`); return r.ok ? r.json() : null; } catch (e) { return null; } }, site);
}

const SESSIONS = {
  // a new visitor on the front door, doing nothing for a while (whatever the landing page plays by itself)
  landing: async h => { await h.goRoot(); await h.wait(minutes * 60000); },
  // normal playback, real time, at three speeds (minutes each)
  play60: async h => { await h.open({ t: h.m.play, speed: "60", play: "1", view: "follow" }); await h.wait(minutes * 60000); },
  play600: async h => { await h.open({ t: h.m.play, speed: "600", play: "1", view: "follow" }); await h.wait(minutes * 60000); },
  play3600: async h => { await h.open({ t: h.m.play, speed: "3600", play: "1", view: "follow" }); await h.wait(minutes * 60000); },
  // movie mode
  movie: async h => { await h.open({ t: h.m.movie, speed: "600", play: "1", movie: "1", view: "follow" }); await h.wait(minutes * 60000); },
  // a mosaic building (Earth Smiled)
  mosaic: async h => { await h.open({ t: h.m.mosaic, speed: "60", play: "1", view: "follow" }); await h.wait(minutes * 60000); },
  // scrubbing and jumping: play at 600, jump to a random published time every 6 s, then back to the start twice
  jump: async h => {
    await h.open({ t: h.m.play, speed: "600", play: "1", view: "follow" });
    const et0 = await h.page.evaluate(() => state.et);
    const n = Math.round(minutes * 10);
    let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < n; i++) {
      const back = i % 5 === 4;   // every fifth jump goes back to where the session started (a viewer re-watching)
      await h.page.evaluate(([et]) => { state.et = et; }, [back ? et0 : et0 + (rnd() - 0.3) * 6 * 3600]);
      await h.wait(6000);
    }
  },
  // camera windows closed and opened while playing (each toggled every 15 s)
  windows: async h => {
    await h.open({ t: h.m.play, speed: "600", play: "1", view: "follow" });
    const n = Math.round(minutes * 4);
    for (let i = 0; i < n; i++) {
      await h.wait(15000);
      await h.page.evaluate(w => { const b = document.querySelector(`[data-act="win"][data-win="${w}"]`); if (b) b.click(); }, i % 2 ? "imgcard" : "wacard");
    }
  },
  // phone-sized session
  phone: async h => { await h.open({ t: h.m.play, speed: "600", play: "1", view: "follow" }); await h.wait(minutes * 60000); },
};
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true,
  userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1" };

const want = (args.sessions || Object.keys(SESSIONS).join(",")).split(",");
const launch = { headless: !args.headed, args: ["--use-gl=angle", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"] };
if (args.channel) launch.channel = args.channel;
const browser = await chromium.launch(launch);
const extra = process.env.CF_ACCESS_CLIENT_ID ? { extraHTTPHeaders: { "CF-Access-Client-Id": process.env.CF_ACCESS_CLIENT_ID, "CF-Access-Client-Secret": process.env.CF_ACCESS_CLIENT_SECRET } } : {};

for (const id of want) {
  const ctx = await browser.newContext({ ...(id === "phone" ? PHONE : { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 }), ...extra });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable", { maxTotalBufferSize: 0, maxResourceBufferSize: 0 });
  const R = new Map();   // requestId -> record
  const t0 = Date.now();
  cdp.on("Network.requestWillBeSent", e => {
    const prev = R.get(e.requestId);
    if (prev && e.redirectResponse) { prev.status = e.redirectResponse.status; prev.done = true; R.set(e.requestId + ":r" + Math.random(), prev); }
    R.set(e.requestId, { url: e.request.url, method: e.request.method, type: e.type, t: Date.now() - t0, initiator: e.initiator && e.initiator.type, cache: "net" });
  });
  cdp.on("Network.requestServedFromCache", e => { const r = R.get(e.requestId); if (r) r.cache = "memory"; });
  cdp.on("Network.responseReceived", e => {
    const r = R.get(e.requestId); if (!r) return;
    r.status = e.response.status;
    if (e.response.fromDiskCache) r.cache = "disk";
    if (e.response.fromServiceWorker) r.cache = "sw";
    if (e.response.fromPrefetchCache) r.cache = "prefetch";
    const hd = Object.fromEntries(Object.entries(e.response.headers || {}).map(([k, v]) => [k.toLowerCase(), v]));
    r.cc = hd["cache-control"] || ""; r.ct = hd["content-type"] || ""; r.cfcache = hd["cf-cache-status"] || "";
    if (hd["x-center"]) r.marker = 1;
  });
  cdp.on("Network.loadingFinished", e => { const r = R.get(e.requestId); if (r) { r.bytes = e.encodedDataLength; r.done = true; r.tEnd = Date.now() - t0; } });
  cdp.on("Network.loadingFailed", e => { const r = R.get(e.requestId); if (r) { r.failed = e.errorText; r.canceled = !!e.canceled; r.done = true; r.tEnd = Date.now() - t0; } });
  page.on("pageerror", e => fs.appendFileSync(path.join(out, `${id}.errors.txt`), e.message + "\n"));

  const steps = [];
  const h = {
    page, ctx, m: {},
    wait: ms => page.waitForTimeout(ms),
    async ready() {
      await page.waitForFunction("document.getElementById('loading') && document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && catalog.byCam && window.cassiniFeeds", null, { timeout: 300000 }).catch(() => {});
      await page.waitForTimeout(1500);
      // the first-visit welcome: a viewer reads it, then "Just explore"
      await page.waitForFunction(() => [...document.querySelectorAll("button")].some(x => /^Just explore$/.test(x.textContent.trim()) && x.offsetParent), null, { timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(3000);
      await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find(x => /^Just explore$/.test(x.textContent.trim()) && x.offsetParent); if (b) b.click(); });
      await page.waitForTimeout(500);
    },
    async goRoot() { await page.goto(site + "/"); await h.ready(); await page.evaluate(() => { if (!state.playing) setPlaying(true); }); steps.push({ t: Date.now() - t0, text: "opened / and pressed play" }); },
    async open(q) {
      await page.goto(`${site}/?${new URLSearchParams(q)}`);
      await h.ready();
      if (q.play === "1") await page.evaluate(() => { if (!state.playing) setPlaying(true); });
      steps.push({ t: Date.now() - t0, text: "opened " + new URLSearchParams(q) });
    },
  };
  // pick the moments from what staging has
  await page.goto(`${site}/robots.txt`).catch(() => {});
  const sl = await spans(page);
  const first = sl && sl.spans && sl.spans.length ? sl.spans[0][0] : "2013-07-19T22:23:19";
  const inside = t => !sl || !sl.spans || sl.spans.some(([a, b]) => t >= a && t < b);
  const pick = (list) => list.find(inside) || first;
  h.m.play = args.play || pick(["2013-07-19T20:00:00", "2006-09-15T14:28:00", "2010-11-30T07:25:10"]);
  h.m.movie = args.movie || pick(["2017-04-26T01:17:00", "2013-07-19T22:23:19", "2005-02-17T05:46:09"]);
  h.m.mosaic = args.mosaic || pick(["2013-07-19T21:30:00", "2006-09-15T14:28:00"]);
  // the recording starts after robots/slices: forget those
  R.clear();
  let error = null;
  try { await SESSIONS[id](h); } catch (e) { error = String(e && e.stack || e).slice(0, 1500); }
  await page.waitForTimeout(2000);
  const reqs = [...R.values()].map(r => ({ ...r, pending: !r.done }));
  const seconds = (Date.now() - t0) / 1000;
  fs.writeFileSync(path.join(out, `${id}.json`), JSON.stringify({ session: id, site, seconds, moments: h.m, spans: sl, steps, error, requests: reqs }));
  const net = reqs.filter(r => r.cache === "net");
  console.log(`${id.padEnd(9)} ${String(reqs.length).padStart(6)} asked  ${String(net.length).padStart(6)} to network  ${(net.reduce((a, r) => a + (r.bytes || 0), 0) / 1e6).toFixed(1)} MB  ${Math.round(seconds)} s${error ? "  ERROR " + error.split("\n")[0] : ""}`);
  await ctx.close();
}
await browser.close();
