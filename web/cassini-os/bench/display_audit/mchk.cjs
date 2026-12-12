// mchk.cjs PAGE sample.json out.jsonl --only i,j --test open|m404|mslow|play [--speeds 600,3600] [--phone]
// Regression checks for the mosaic-wait fix. Every camera-window state is sampled each animation frame in the page
// (src/dsrc kind, has-frame, wellmsg text) so blank windows, stuck Loading cards and delays can be timed.
//  open : fresh page opened paused (?t=) on a frame inside the pass; 12 s timeline
//  m404 : page opened before the pass, every /frames/mosaic answered 404; jump into the pass; 6 s timeline
//  mslow: as m404 but every /frames/mosaic delayed 4 s (then served); 9 s timeline
//  play : page opened 40 s of mission before the pass, played at each speed for PLAYSEC s
const { chromium, devices } = require("playwright-core"); const fs = require("fs");
const argv = process.argv.slice(2), pos = [], opt = {};
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) { opt[argv[i].slice(2)] = argv[i + 1]; i++; } else pos.push(argv[i]); }
const [pageF, sampleF, outF] = pos; const PAGE = fs.readFileSync(pageF); const S = JSON.parse(fs.readFileSync(sampleF));
const only = opt.only.split(",").map(Number), TEST = opt.test, SPEEDS = (opt.speeds || "600,3600").split(",").map(Number), PLAYSEC = +(opt.playsec || 25);
const iso = et => new Date((et + 946727935.816) * 1000).toISOString().slice(0, 19);
const BASE = "http://192.168.68.51:8981";
(async () => {
  const br = await chromium.launch({ channel: "chrome", args: ["--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks", "--disable-renderer-backgrounding", "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows"] });
  const out = fs.createWriteStream(outF);
  const jobs = [];
  for (const i of only) { if (TEST === "play") for (const sp of SPEEDS) jobs.push([i, sp]); else jobs.push([i, null]); }
  let q = 0;
  await Promise.all([0, 1, 2, 3].map(async () => { while (q < jobs.length) { const [i, sp] = jobs[q++]; const r = S[i];
    const ctx = await br.newContext(opt.phone ? { ...devices["iPhone 13"] } : { viewport: { width: 1600, height: 1000 } }); const page = await ctx.newPage();
    await page.route(u => new URL(u).pathname === "/", rt => rt.request().resourceType() === "document" ? rt.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: PAGE }) : rt.continue());
    const mos = [];
    page.on("response", x => { const u = x.url(); if (u.includes("/frames/mosaic")) mos.push({ s: x.status(), u: u.replace(BASE, "").slice(0, 160) }); });
    let armed = true;
    if (TEST === "m404" || TEST === "mslow") await page.route(u => u.pathname.startsWith("/frames/mosaic"), async rt => {
      if (!armed) return rt.continue();
      if (TEST === "m404") return rt.fulfill({ status: 404, body: "no" });
      await new Promise(res => setTimeout(res, 4000)); return rt.continue().catch(() => {}); });
    await page.addInitScript(cam => {
      localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 }));
      window.__tl = []; let last = "";
      const kind = u => !u ? "none" : u.includes("/frames/mosaic/") ? "mosaic" : u.includes("/frames/movie/") ? "movie" : u.includes("color.webp") ? "colour" : u.includes("/frames/processed/") ? "plain" : u.startsWith("blob:") ? "drawn" : "other";
      const tick = () => {
        const c = [...document.querySelectorAll(`[data-cam="${cam}"]`)].find(c => c.querySelector("img.shot"));
        if (c) { const im = c.querySelector("img.shot"), well = c.querySelector(".well"), msg = c.querySelector(".wellmsg"), win = c.closest(".win") || c;
          const winVis = getComputedStyle(win).display !== "none" && win.getBoundingClientRect().width > 20;
          const s = im.dataset.src || im.getAttribute("src") || "";
          const st = [kind(s), (s.match(/[NW]1\d{9}_\d+/g) || []).slice(-1)[0] || "", well.classList.contains("has-frame") ? 1 : 0, winVis ? 1 : 0, im.naturalWidth + "x" + im.naturalHeight,
            (!well.classList.contains("has-frame") && msg ? msg.textContent.trim().slice(0, 50) : "")].join("|");
          let et = null; try { et = Math.round(state.et); } catch (e) {}
          if (st !== last) { last = st; window.__tl.push({ t: Math.round(performance.now()), et, st }); }
        }
        requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    }, r.cam);
    const rec = { i, obs: r.obs, cam: r.cam, label: r.label, test: TEST, speed: sp, et0: r.et[0], et1: r.et[r.et.length - 1] };
    try {
      const PICK = opt.pick ? JSON.parse(fs.readFileSync(opt.pick)) : {}; const j = PICK[i] != null ? PICK[i] : Math.floor(r.ids.length / 2);
      const t0 = TEST === "open" ? iso(r.et[j] + 1) : TEST === "play" ? iso(r.et[0] - 40) : iso(r.et[0] - 30);
      rec.frame = TEST === "play" ? null : r.ids[j];
      await page.goto(`${BASE}/?t=${t0}&view=follow&play=0&welcome=0&tour=0`, { timeout: 120000 });
      await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 240000, polling: 250 });
      rec.tReady = await page.evaluate(() => Math.round(performance.now()));
      if (TEST === "open") await page.waitForTimeout(12000);
      else if (TEST === "m404" || TEST === "mslow") {
        await page.waitForTimeout(5000);
        rec.tJump = await page.evaluate(et => { setTime(et + 1); return Math.round(performance.now()); }, r.et[j]);
        await page.waitForTimeout(TEST === "m404" ? 6000 : 9000);
      } else {
        await page.waitForTimeout(5000);
        rec.tJump = await page.evaluate(sp => { setSpeed(sp); setPlaying(true); return Math.round(performance.now()); }, sp);
        await page.waitForTimeout(PLAYSEC * 1000);
        await page.evaluate(() => setPlaying(false));
      }
      rec.tl = await page.evaluate(() => window.__tl);
      rec.res = await page.evaluate(() => performance.getEntriesByType("resource").filter(e => e.name.includes("/frames/mosaic/") && !e.name.includes("warm=1")).map(e => ({ u: e.name.replace(/^https?:\/\/[^/]*/, "").slice(0, 120), s: Math.round(e.startTime), e: Math.round(e.responseEnd) })));
      rec.mos = mos;
    } catch (e) { rec.error = String(e).slice(0, 300); }
    out.write(JSON.stringify(rec) + "\n"); console.log(i, sp || "", TEST, rec.error || (rec.tl || []).length); await ctx.close(); } }));
  out.end(); await br.close();
})();
