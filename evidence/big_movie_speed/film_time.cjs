// Big-movie measurements for Cassini OS (public page, films made in the browser).
//   node film_time.cjs export BASE FROM UNTIL CAMS OUT.json     make the film of a stretch, time each stage, sample memory
//   node film_time.cjs plan   BASE FROM UNTIL CAMS OUT.json     only plan it (how many pictures)
// env: HEADED=1, NET=ms (latency added to every request), MAXGB (abort when Chrome's memory passes it, default 24),
//      SAVE=file.mp4 (write the film to disk), SOUND=1, SIZE=512|1024, FPS=auto|n, PRE='js run before', PATCHES=file.json
let chromium; try { ({ chromium } = require("playwright-core")); } catch (e) { ({ chromium } = require("playwright")); }
const fs = require("fs"), cp = require("child_process");
const [mode, base, FROM, UNTIL, CAMS = "N", out] = process.argv.slice(2);
const env = process.env, MAXGB = +(env.MAXGB || 24);
const sh = c => { try { return cp.execSync(c, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }); } catch (e) { return ""; } };

const wrap = name => [`async function ${name}(`, `async function ${name}(...a) { const t = performance.now(); let r; __T.${name}Open = (__T.${name}Open || 0) + 1; try { r = await ${name}0(...a); return r; } finally { __T.${name}Open--; __T.${name} = (__T.${name} || 0) + performance.now() - t; __T.${name}N = (__T.${name}N || 0) + 1; if (r) __T.${name}Ok = (__T.${name}Ok || 0) + 1; } }\n  async function ${name}0(`];
const PATCHES = [
  ["const e = pics[n], got = await todo.shift(), { what } = got;",
   "const __t0 = performance.now(); const e = pics[n], got = await todo.shift(), { what } = got; const __t1 = performance.now(); __T.wait += __t1 - __t0;"],
  ["const was = panes[e.cam];", "const __t2 = performance.now(); __T.read += __t2 - __t1; const was = panes[e.cam];"],
  ["if (got.cs) {", "const __t3 = performance.now(); __T.same += __t3 - __t2; if (got.cs) {"],
  ["let viewMoved = false;", "const __t4 = performance.now(); __T.draw += __t4 - __t3; let viewMoved = false;"],
  ["at += e.frames;", "const __t5 = performance.now(); __T.frame += __t5 - __t4; at += e.frames;"],
  ["while (venc.encodeQueueSize > 4) await sleep(5);", "while (venc.encodeQueueSize > 4) await sleep(5); __T.encq += performance.now() - __t5; __T.n = n + 1; __T.loop = performance.now() - t0; __T.total = pics.length;"],
  ["await venc.flush();", "const __f0 = performance.now(); await venc.flush(); __T.flush = performance.now() - __f0;"],
  ["muxer.finalize();", "const __m0 = performance.now(); muxer.finalize(); __T.finalize = performance.now() - __m0; __T.target = target.buffer.byteLength;"],
  ["const blob = new Blob([lastHeld(target.buffer, lastHold / 1e6)]", "const __b0 = performance.now(); const __lh = lastHeld(target.buffer, lastHold / 1e6); __T.lastHeld = performance.now() - __b0; __T.lastHeldCopied = __lh !== target.buffer; const blob = new Blob([__lh]"],
  ["muxer.addVideoChunkRaw(data, c.type, c.timestamp, holds.get(c.timestamp) ?? c.duration ?? 0, m); holds.delete(c.timestamp);",
   "muxer.addVideoChunkRaw(data, c.type, c.timestamp, holds.get(c.timestamp) ?? c.duration ?? 0, m); holds.delete(c.timestamp); __T.bytes += data.byteLength; __T.chunks++;"],
  wrap("movieHere"), wrap("rollingHere"), wrap("fetchPicture"), wrap("fetchBlob"),
  ["const me = got.cs, later = (await Promise.all(todo.slice(0, CS.SPAN))).map(r => r.cs).filter(Boolean);",
   "const me = got.cs, __w0 = performance.now(), later = (await Promise.all(todo.slice(0, CS.SPAN))).map(r => r.cs).filter(Boolean); __T.waitCs = (__T.waitCs || 0) + performance.now() - __w0;"],
  ["const px = cg.getImageData(0, 0, c.width, c.height), st = CS.math.palette(px.data, c.width, c.height);",
   "const __p0 = performance.now(), px = cg.getImageData(0, 0, c.width, c.height), st = CS.math.palette(px.data, c.width, c.height); __T.palette = (__T.palette || 0) + performance.now() - __p0;"],
  ["if (me.st && CS.math.smoothed(me.px.data, me.st, CS.math.wanted(run.map(q => q.st), i, CS.SPAN), cs)) {",
   "const __s0 = performance.now(), __sm = me.st && CS.math.smoothed(me.px.data, me.st, CS.math.wanted(run.map(q => q.st), i, CS.SPAN), cs); __T.smooth = (__T.smooth || 0) + performance.now() - __s0; if (__sm) {"],
  ...(env.PATCHES ? JSON.parse(fs.readFileSync(env.PATCHES, "utf8")) : []),
];

(async () => {
  const origin = new URL(base).origin;
  const br = await chromium.launch({ channel: "chrome", headless: !env.HEADED,
    args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`, "--enable-precise-memory-info", "--ignore-certificate-errors", "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"] });
  const ctx = await br.newContext({ viewport: { width: 1680, height: 1000 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const logs = [];
  page.on("pageerror", e => { logs.push("PAGEERROR " + e.message); console.log("PAGEERROR", e.message); });
  page.on("console", m => { if (/warn|error/.test(m.type())) { const t = m.text().slice(0, 300); if (logs.length < 200) logs.push(m.type() + " " + t); } });
  page.on("crash", () => { console.log("PAGE CRASHED"); logs.push("PAGE CRASHED"); });
  const cdp = await ctx.newCDPSession(page), bcdp = await br.newBrowserCDPSession();
  // the document patched through CDP Fetch (page.route would turn the HTTP cache off for everything)
  const notFound = [];
  await cdp.send("Fetch.enable", { patterns: [{ urlPattern: "*", resourceType: "Document", requestStage: "Response" }] });
  cdp.on("Fetch.requestPaused", async ev => {
    try {
      const { body, base64Encoded } = await cdp.send("Fetch.getResponseBody", { requestId: ev.requestId });
      let text = base64Encoded ? Buffer.from(body, "base64").toString("utf8") : body;
      if (text.includes("cassiniPublic")) for (const [a, b] of PATCHES) { if (text.split(a).length !== 2) notFound.push(a); else text = text.replace(a, () => b); }
      await cdp.send("Fetch.fulfillRequest", { requestId: ev.requestId, responseCode: ev.responseStatusCode || 200,
        responseHeaders: (ev.responseHeaders || []).filter(h => !/^content-(length|encoding)$/i.test(h.name)), body: Buffer.from(text).toString("base64") });
    } catch (e) { console.log("patch failed", e.message); await cdp.send("Fetch.continueRequest", { requestId: ev.requestId }).catch(() => {}); }
  });
  if (env.NET) {
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: +env.NET, downloadThroughput: -1, uploadThroughput: -1 });
  }
  await page.addInitScript(() => {
    try { localStorage.clear(); } catch (e) {}
    window.__T = { wait: 0, read: 0, same: 0, draw: 0, frame: 0, encq: 0, n: 0, bytes: 0, chunks: 0 };
    // every request, by kind: count, seconds (start to end), bytes over the wire, from the browser's cache
    const R = window.__R = {};
    const kindOf = u => {
      let p; try { p = new URL(u); } catch (e) { return "other"; }
      const q = p.searchParams, path = p.pathname;
      if (/\.json$/.test(path)) return path.startsWith("/frames/") ? "table:" + path.split("/").slice(2, -1).join("/") + (/\/[^/]*$/.exec(path)[0].replace(/[NW]\d{10}_\d+/, "ID")) : path.startsWith("/data/") ? "data" : "json";
      if (/^\/data\//.test(path)) return "data";
      if (/^\/frames\/movie\//.test(path)) return (q.get("mode") === "rolling" ? "rolling" : q.get("color") === "0" ? "plane" : "movie") + ":" + (q.get("size") || "");
      const m = /^\/frames\/(mosaic|color|processed)\//.exec(path);
      if (m) return (q.get("warm") ? "note" : m[1]) + ":" + (q.get("size") || "");
      if (/^\/frames\/[NW]\d{10}_\d+\.webp$/.test(path)) return "frame:" + (q.get("size") || "");
      return "other";
    };
    new PerformanceObserver(l => { for (const e of l.getEntries()) {
      const k = kindOf(e.name), r = R[k] || (R[k] = { n: 0, s: 0, bytes: 0, cached: 0, failed: 0, ttfb: 0, stall: 0 });
      r.n++; r.s += e.duration / 1000; r.bytes += e.transferSize || 0; if (!e.transferSize && e.decodedBodySize) r.cached++;
      if (e.responseStatus >= 400) r.failed++;
      if (e.requestStart) { r.ttfb += (e.responseStart - e.requestStart) / 1000; r.stall += (e.requestStart - e.startTime) / 1000; }
    } }).observe({ type: "resource", buffered: true });
  });
  const u = new URL(base); u.searchParams.set("t", FROM); u.searchParams.set("play", "0"); u.searchParams.set("welcome", "0");
  const tLoad = Date.now();
  await page.goto(u.href, { timeout: 300000 });
  await page.waitForFunction("document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && window.cassiniExport", null, { timeout: 300000 });
  const loadMs = Date.now() - tLoad;
  if (notFound.length) console.log("PATCH NOT FOUND", notFound);
  await page.waitForTimeout(2500);
  if (env.PRE) await page.evaluate(env.PRE);

  // ---------- memory: every Chrome process of this browser, sampled ----------
  const mem = { max: {}, maxTotal: 0, maxFoot: 0, series: [] };
  let stopMem = false, aborted = "";
  const pids = async () => { try { return (await bcdp.send("SystemInfo.getProcessInfo")).processInfo; } catch (e) { return []; } };
  const sample = async () => {
    const ps = await pids(); if (!ps.length) return null;
    const rss = {}; let total = 0;
    for (const line of sh(`ps -o pid=,rss= -p ${ps.map(p => p.id).join(",")}`).trim().split("\n")) {
      const [pid, kb] = line.trim().split(/\s+/).map(Number), p = ps.find(x => x.id === pid); if (!p) continue;
      rss[p.type] = (rss[p.type] || 0) + kb / 1048576; total += kb / 1048576;
    }
    // phys_footprint (what Activity Monitor shows: includes compressed and GPU-owned memory)
    let foot = 0; const fp = {};
    const o = sh(`/usr/bin/footprint ${ps.map(p => `-p ${p.id}`).join(" ")} 2>/dev/null | grep -E "^[A-Za-z].*\\[[0-9]+\\].*Footprint|Footprint:"`);
    for (const m of o.matchAll(/\[(\d+)\][^\n]*?Footprint:\s*([\d.]+)\s*(KB|MB|GB)/g)) {
      const gb = +m[2] * { KB: 1 / 1048576, MB: 1 / 1024, GB: 1 }[m[3]], p = ps.find(x => x.id === +m[1]);
      foot += gb; if (p) fp[p.type] = (fp[p.type] || 0) + gb;
    }
    const free = +sh("sysctl -n kern.memorystatus_level") || null;
    return { rss, total, foot, fp, free };
  };
  const t0 = Date.now();
  const loop = (async () => {
    while (!stopMem) {
      const s = await sample();
      if (s) {
        for (const k in s.rss) mem.max[k] = Math.max(mem.max[k] || 0, s.rss[k]);
        for (const k in s.fp) mem.max["foot:" + k] = Math.max(mem.max["foot:" + k] || 0, s.fp[k]);
        mem.maxTotal = Math.max(mem.maxTotal, s.total); mem.maxFoot = Math.max(mem.maxFoot, s.foot);
        let prog = null; try { prog = await page.evaluate("({ n: __T.n, heap: performance.memory ? performance.memory.usedJSHeapSize : 0, tot: performance.memory ? performance.memory.totalJSHeapSize : 0, x: window.__X || null })"); } catch (e) {}
        mem.series.push({ t: (Date.now() - t0) / 1000, total: +s.total.toFixed(2), foot: +s.foot.toFixed(2), renderer: +(s.fp.renderer || s.rss.renderer || 0).toFixed(2), gpu: +(s.fp.GPU || s.rss.GPU || 0).toFixed(2), free: s.free, ...(prog || {}) });
        if (Math.max(s.foot, s.total) > MAXGB || (s.free != null && s.free < 12)) { aborted = `memory guard: chrome ${Math.max(s.foot, s.total).toFixed(1)} GB, system level ${s.free}`; console.log("ABORT", aborted); stopMem = true; try { await br.close(); } catch (e) {} }
      }
      await new Promise(r => setTimeout(r, 3000));
    }
  })();

  const result = { mode, base, FROM, UNTIL, CAMS, loadMs, chrome: br.version(), net: env.NET || 0, notFound };
  const write = () => { if (out) fs.writeFileSync(out, JSON.stringify({ ...result, mem, logs, aborted }, null, 1)); };
  try {
    result.setup = await page.evaluate(async ({ FROM, UNTIL, CAMS, SIZE, FPS, SOUND }) => {
      const S = cassiniSettings, EX = cassiniExport;
      S.set("export.size", SIZE); S.set("export.sound", SOUND); S.set("export.caption", true); S.set("export.boomerang", false);
      if (FPS === "auto") S.set("export.adaptive", true); else { S.set("export.adaptive", false); S.set("export.fps", +FPS); }
      EX.state.cams = CAMS;
      EX.mark(utcToEt(FROM), utcToEt(UNTIL), "new");
      EX.state.cams = CAMS;
      const key = EX.params();
      const t0 = performance.now(), got = await EX.planOf(key), planMs = performance.now() - t0;
      if (!got.ok) return { error: got.error, key };
      const p = got.plan, n = { N: 0, W: 0 }, first = {}; p.pictures.forEach(e => { n[e.cam]++; first[e.first] = (first[e.first] || 0) + 1; });
      window.__key = key;
      const hw = async h => { try { return (await VideoEncoder.isConfigSupported({ codec: "avc1.640033", width: p.width, height: p.height, bitrate: 6e6, framerate: 30, hardwareAcceleration: h })).supported; } catch (e) { return String(e); } };
      return { key, planMs, count: p.count, frames: p.frames, seconds: p.seconds, rate: p.rate, width: p.width, height: p.height, cams: n, first, planJson: JSON.stringify(p).length,
        public: EX.isPublic, secure: isSecureContext, encoder: !!window.VideoEncoder, hw: await hw("prefer-hardware"), sw: await hw("prefer-software"), cores: navigator.hardwareConcurrency, stabilizeLocal: S.get("movies.stabilizeLocal") };
    }, { FROM, UNTIL, CAMS, SIZE: +(env.SIZE || 1024), FPS: env.FPS || "auto", SOUND: !!env.SOUND });
    console.log("setup", JSON.stringify(result.setup));
    write();
    if (mode === "export" && !result.setup.error) {
      await page.evaluate(() => {
        window.__X = { state: "running", said: "" };
        const t0 = performance.now();
        cassiniExport.makeFilm(window.__key, { tell: (t, f) => { window.__X.said = t; window.__X.frac = f; } }).then(r => {
          window.__film = r;
          window.__X = { state: r && r.blob ? "done" : "failed", error: r && r.error, ms: performance.now() - t0, bytes: r && r.blob ? r.blob.size : 0, made: r && r.made, name: r && r.name };
        }, e => { window.__X = { state: "failed", error: String(e && e.stack || e), ms: performance.now() - t0 }; });
      });
      let last = 0;
      for (;;) {
        await new Promise(r => setTimeout(r, 2000));
        if (aborted) break;
        let x; try { x = await page.evaluate("({ X: window.__X, T: window.__T, R: window.__R })"); } catch (e) { result.evalError = String(e).slice(0, 300); break; }
        result.X = x.X; result.T = x.T; result.R = x.R;
        if (Date.now() - last > 30000) { last = Date.now(); console.log(((Date.now() - t0) / 1000).toFixed(0) + "s", x.T.n, "/", x.T.total, x.X.said || "", "chrome GB", mem.series.length ? mem.series[mem.series.length - 1].foot : "?"); write(); }
        if (x.X.state !== "running") break;
      }
      console.log("export", JSON.stringify(result.X));
      if (!aborted && result.X && result.X.state === "done") {
        // the film checked from its own tables: how many video samples, how long
        result.film = await page.evaluate(async () => {
          const b = window.__film.blob, head = new DataView(await b.slice(0, Math.min(b.size, 64 * 1024 * 1024)).arrayBuffer());
          const name = o => String.fromCharCode(head.getUint8(o + 4), head.getUint8(o + 5), head.getUint8(o + 6), head.getUint8(o + 7));
          const boxes = (from, to) => { const r = []; for (let o = from; o + 8 <= to;) { let n = head.getUint32(o); if (n === 1) n = Number(head.getBigUint64(o + 8)); if (n < 8) break; r.push({ o, n, t: name(o) }); o += n; } return r; };
          const top = boxes(0, head.byteLength), moov = top.find(x => x.t === "moov");
          if (!moov || moov.o + moov.n > head.byteLength) return { top: top.map(x => [x.t, x.n]) };
          const find = (b, t) => boxes(b.o + 8, b.o + b.n).find(x => x.t === t);
          const trak = boxes(moov.o + 8, moov.o + moov.n).filter(x => x.t === "trak")[0], mdia = find(trak, "mdia"), mdhd = find(mdia, "mdhd"), stbl = find(find(mdia, "minf"), "stbl");
          const stts = find(stbl, "stts"), stsz = find(stbl, "stsz"), scale = head.getUint32(mdhd.o + 20), dur = head.getUint32(mdhd.o + 24);
          let samples = 0, least = Infinity; for (let i = 0, c = head.getUint32(stts.o + 12); i < c; i++) { samples += head.getUint32(stts.o + 16 + 8 * i); least = Math.min(least, head.getUint32(stts.o + 20 + 8 * i)); }
          return { top: top.map(x => [x.t, x.n]), moov: moov.n, samples, sizes: head.getUint32(stsz.o + 16), seconds: dur / scale, leastHold: least / scale };
        });
        console.log("film", JSON.stringify(result.film));
        if (env.SAVE) {
          const size = result.X.bytes, CH = 8 * 1024 * 1024, fd = fs.openSync(env.SAVE, "w");
          for (let o = 0; o < size; o += CH) {
            const b64 = await page.evaluate(async ([o, CH]) => { const a = new Uint8Array(await window.__film.blob.slice(o, o + CH).arrayBuffer()); let s = ""; for (let i = 0; i < a.length; i += 32768) s += String.fromCharCode.apply(null, a.subarray(i, i + 32768)); return btoa(s); }, [o, CH]);
            fs.writeSync(fd, Buffer.from(b64, "base64"));
          }
          fs.closeSync(fd);
        }
      }
    }
  } catch (e) { result.error = String(e && e.stack || e).slice(0, 600); console.log("ERROR", result.error); }
  stopMem = true; await loop.catch(() => {});
  write();
  try { await br.close(); } catch (e) {}
  console.log("peak chrome GB (footprint)", mem.maxFoot.toFixed(2), "rss", mem.maxTotal.toFixed(2), JSON.stringify(mem.max));
})();
