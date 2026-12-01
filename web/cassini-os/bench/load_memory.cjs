// First load and memory bench for Cassini OS: opens the page cold (a new browser, an empty cache), and reports what
// the first load fetched and waited for, then how much memory the page holds once it is up, after a stretch of
// playback and after a few jumps. Writes OUT.json; prints a summary. The before/after tool for a change to what the
// page loads or keeps (textures, models, scripts, picture caches).
//   npm i playwright-core
//   node load_memory.cjs URL OUT [T=2013-06-26T12:00:00 SPEED=3600 W=1440 H=900 DPR=2]
//     URL   the page (http://192.168.68.52:8765/, a preview port, or the staging site)
//     T     the moment it opens on (UTC), paused; playback starts from it
//   RUNS=3        cold loads timed (each a new browser); the memory steps run in the last one only
//   PLAY_SECS=40  seconds of playback at SPEED before the "played" memory reading (0 skips it)
//   JUMPS=t1,t2   moments (UTC) jumped to, 6 s each, before the "jumped" reading (default: three spread over T's year;
//                 JUMPS=none skips it)
//   CHANNEL=chrome  the installed Google Chrome; SOFTWARE=1 SwiftShader and THREE_DIR=.../three/package for a cloud
//                 container; HEADED=1 shows the window
//   NET=ms,down,up  the link as Chrome emulates it (NET=20,100,50 home Wi-Fi; NET=80,30,10 away; NET=150,10,3 a phone)
//   CPU=4         CPU slowed this many times (a phone)
//   HEADERS_FILE=path  a JSON file of extra request headers sent to URL's host only (a Cloudflare Access service
//                 token: {"CF-Access-Client-Id": "...", "CF-Access-Client-Secret": "..."}); never printed or saved
//   READY='js'    the page's "up" condition, when it is not Cassini OS's own
//   PAGE_FILE=path  the page itself from this file (a built web/cassini-os/index.html) in place of the server's, the
//                 rest from URL's server: a change to the page measured against a running server's data
//   SETTINGS='{"movies.colorSmooth":false}'  Settings set once the page is up (cassiniSettings.set), before the readings
//   SHOT=prefix   a screenshot of the page after the "loaded" reading (prefix-loaded.png) and after the last jump
//                 (prefix-jumped.png), both paused and with the camera at rest (atRest): the same moments from two
//                 pages, for a pixel comparison
//   SEEN=1        open as a returning visitor (the welcome marked seen), so a screenshot shows the scene and not
//                 the first-visit dialog over it; by default every load is a first visit
//   SETTLE_SECS=30  seconds the page then sits still before the "settled" reading (0 skips it)
//   NO_BREAKDOWN=1  skip Chrome's own by-allocator breakdown of each reading (a memory-infra dump, a second or two)
//   PIECES=1      under each reading, what every group of 64 MB or more is made of: how many pieces of each size
//                 ("140 x 4.2 MB" is 140 decoded 1024 x 1024 pictures) and the name of its largest piece
// Memory readings: the JS heap after a forced collection (CDP), the bytes of every live WebGL texture (counted as
// the page uploads them: width x height x 4, a third more with mipmaps), every canvas's backing store, the decoded
// size of the pictures in the document, the resident memory of the browser's renderer and GPU processes (ps), and
// Chrome's own breakdown of those two by allocator (breakdown below).
let chromium;
try { ({ chromium } = require("playwright-core")); } catch (e) { ({ chromium } = require("playwright")); }
const fs = require("fs"), { execFileSync } = require("child_process");
const env = process.env, RUNS = +(env.RUNS || 3), PLAY_SECS = +(env.PLAY_SECS ?? 40), SETTLE_SECS = +(env.SETTLE_SECS ?? 30);
// (W, H and DPR can also be given by name: W=390 H=844 DPR=3 node load_memory.cjs URL OUT)
const [url, out, T = "2013-06-26T12:00:00", SPEED = 3600, W = env.W || 1440, H = env.H || 900, DPR = env.DPR || 2] = process.argv.slice(2);
if (!url || !out) { console.error("node load_memory.cjs URL OUT [T SPEED W H DPR]"); process.exit(2); }
// (asked from the first moment of the load, before #loading exists: a condition that throws is "not yet", never a failure)
const READY = "(() => { try { return !!(" + (env.READY || "document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && catalog.byCam && window.cassiniFeeds") + "); } catch (e) { return false; } })()";
const MB = n => +(n / 1048576).toFixed(1);

// runs in the page before any of its scripts: counts the bytes of every WebGL texture the page uploads
function hookTextures() {
  const live = window.__tex = new Map();   // WebGLTexture -> { w, h, bytes, mips, faces }
  const bound = new WeakMap();              // context -> { target: texture }
  const bpp = (gl, format, type) => {
    const one = format === gl.LUMINANCE || format === gl.ALPHA || format === 0x1903 /* RED */ ? 1 : format === gl.LUMINANCE_ALPHA || format === 0x8227 /* RG */ ? 2 : 4;
    return one * (type === gl.FLOAT ? 4 : type === 0x140B || type === 0x8D61 /* HALF_FLOAT */ ? 2 : 1);
  };
  const sized = { 0x8058: 4, 0x8051: 4, 0x8229: 1, 0x822B: 2, 0x881A: 8, 0x8814: 16, 0x822D: 2, 0x822E: 4, 0x8C43: 4, 0x8C41: 4 };   // RGBA8, RGB8, R8, RG8, RGBA16F, RGBA32F, R16F, R32F, SRGB8_ALPHA8, SRGB8
  const faceOf = (gl, target) => (target >= gl.TEXTURE_CUBE_MAP_POSITIVE_X && target <= gl.TEXTURE_CUBE_MAP_POSITIVE_X + 5 ? gl.TEXTURE_CUBE_MAP : target);
  for (const C of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) {
    if (!C) continue;
    const P = C.prototype, wrap = (name, fn) => { const o = P[name]; if (o) P[name] = function (...a) { try { fn(this, a); } catch (e) {} return o.apply(this, a); }; };
    wrap("bindTexture", (gl, [target, tex]) => { let b = bound.get(gl); if (!b) bound.set(gl, b = {}); b[target] = tex; });
    wrap("deleteTexture", (gl, [tex]) => { live.delete(tex); });
    const note = (gl, target, level, w, h, per) => {
      if (level !== 0) return;
      const tex = (bound.get(gl) || {})[faceOf(gl, target)]; if (!tex) return;
      const r = live.get(tex) || { w: 0, h: 0, bytes: 0, mips: false, faces: 0 };
      if (faceOf(gl, target) === gl.TEXTURE_CUBE_MAP) { r.faces++; r.bytes += w * h * per; } else r.bytes = w * h * per;
      r.w = w; r.h = h; r.at = Math.round(performance.now());
      live.set(tex, r);
    };
    wrap("texImage2D", (gl, a) => {
      if (a.length >= 9) return note(gl, a[0], a[1], a[3], a[4], bpp(gl, a[6], a[7]));
      const s = a[5] || {}, w = s.videoWidth || s.naturalWidth || s.width || 0, h = s.videoHeight || s.naturalHeight || s.height || 0;
      note(gl, a[0], a[1], w, h, bpp(gl, a[3], a[4]));
    });
    wrap("texStorage2D", (gl, [target, levels, internal, w, h]) => {
      note(gl, target, 0, w, h, sized[internal] || 4);
      const tex = (bound.get(gl) || {})[target]; if (tex && levels > 1 && live.get(tex)) live.get(tex).mips = true;
    });
    wrap("compressedTexImage2D", (gl, [target, level, , w, h, , data]) => { note(gl, target, level, w, h, 0); const tex = (bound.get(gl) || {})[faceOf(gl, target)]; if (level === 0 && tex && live.get(tex)) live.get(tex).bytes = data ? data.byteLength || 0 : 0; });
    wrap("generateMipmap", (gl, [target]) => { const tex = (bound.get(gl) || {})[target]; if (tex && live.get(tex)) live.get(tex).mips = true; });
  }
  window.__texReport = () => {
    const rows = [...live.values()].map(r => ({ w: r.w, h: r.h, bytes: Math.round(r.bytes * (r.mips ? 4 / 3 : 1)), mips: r.mips, at: r.at }));
    rows.sort((a, b) => b.bytes - a.bytes);
    return { count: rows.length, bytes: rows.reduce((s, r) => s + r.bytes, 0), top: rows.slice(0, 12) };
  };
}

// what the document holds besides textures: canvases' backing stores and its pictures decoded
const DOM_REPORT = `(() => {
  const cs = [...document.querySelectorAll("canvas")], ims = [...document.images];
  const canv = cs.map(c => ({ id: c.id || c.className || "", w: c.width, h: c.height, bytes: c.width * c.height * 4 })).sort((a, b) => b.bytes - a.bytes);
  return { canvases: { count: cs.length, bytes: canv.reduce((s, c) => s + c.bytes, 0), top: canv.slice(0, 6) },
           images: { count: ims.length, decodedBytes: ims.reduce((s, i) => s + i.naturalWidth * i.naturalHeight * 4, 0) },
           nodes: document.getElementsByTagName("*").length };
})()`;

// the first load's requests, from the page's Resource Timing: totals by kind, the biggest, and what the page waited for
// A screenshot waits until the camera is at rest. The follow view eases toward the camera's boresight frame by frame
// (easeDir: 1.2 s to close 63% of the gap, a frame counting 0.1 s at most), so six seconds after the page is up it is
// still turning by a few pixels, and two pages that spent different time in long frames while loading are at
// different points of that turn: their pictures then differ by a fraction of a pixel everywhere (stars, ring edges,
// labels), which is the timing and not the page. At rest the ease has stopped (under 1e-6 rad) and the pose repeats.
async function atRest(page, what) {
  const r = await page.evaluate(() => new Promise(done => {
    let last = "", same = 0, n = 0;
    const tick = () => {
      const now = [...camera.position.toArray(), ...camera.quaternion.toArray()].join(",");
      same = now === last ? same + 1 : 0; last = now;
      if (same >= 20 || ++n > 2400) done({ rest: same >= 20, frames: n, pose: now, et: state.et });
      else requestAnimationFrame(tick);
    };
    tick();
  }));
  console.log(`  screenshot ${what}: the camera ${r.rest ? "at rest" : "STILL MOVING"} after ${r.frames} frames; et ${r.et}; pose ${r.pose}`);
  return r;
}
const LOAD_REPORT = `(readyAt => {
  const kind = u => {
    const p = new URL(u, location.href), path = p.pathname;
    if (p.host !== location.host && !/frames/.test(path)) return /font/.test(p.host) ? "fonts (other host)" : "scripts (other host)";
    if (/\\/frames\\/.*\\.json/.test(path)) return "tables";
    if (/\\/frames\\//.test(path)) return "pictures";
    if (/textures\\/sky/.test(path)) return "sky map";
    if (/huygens_map/.test(path)) return "Huygens landing maps";
    if (/textures\\/models|\\.mesh\\./.test(path)) return "shape models";
    if (/models\\//.test(path)) return "spacecraft models";
    if (/textures\\//.test(path)) return "surface maps";
    if (/data\\/(months|tracks|attitude)|\\.ctrk|\\.b64\\.txt/.test(path)) return "tracks and pointing";
    if (/data\\//.test(path)) return "data json";
    return "other";
  };
  const rs = performance.getEntriesByType("resource"), nav = performance.getEntriesByType("navigation")[0] || {};
  const rows = rs.map(r => ({ url: r.name.replace(location.origin, "").slice(0, 140), kind: kind(r.name), start: Math.round(r.startTime), end: Math.round(r.responseEnd),
    transfer: r.transferSize, encoded: r.encodedBodySize, decoded: r.decodedBodySize, protocol: r.nextHopProtocol,
    queued: Math.round(Math.max(0, (r.requestStart || r.startTime) - r.startTime)) }));
  rows.unshift({ url: "(the page)", kind: "page", start: 0, end: Math.round(nav.responseEnd || 0), transfer: nav.transferSize || 0, encoded: nav.encodedBodySize || 0, decoded: nav.decodedBodySize || 0, protocol: nav.nextHopProtocol, queued: 0 });
  const by = {};
  for (const r of rows) { const k = by[r.kind] = by[r.kind] || { requests: 0, transfer: 0, encoded: 0, decoded: 0, before_ready: 0, last_end: 0 }; k.requests++; k.transfer += r.transfer; k.encoded += r.encoded; k.decoded += r.decoded; if (r.end <= readyAt) { k.before_ready++; k.last_end = Math.max(k.last_end, r.end); } }
  const paint = Object.fromEntries(performance.getEntriesByType("paint").map(p => [p.name, Math.round(p.startTime)]));
  return { readyAt: Math.round(readyAt), nav: { ttfb: Math.round(nav.responseStart || 0), html_done: Math.round(nav.responseEnd || 0), dom_interactive: Math.round(nav.domInteractive || 0),
             dom_content_loaded: Math.round(nav.domContentLoadedEventEnd || 0), load: Math.round(nav.loadEventEnd || 0) }, paint,
           requests: rows.length, transfer: rows.reduce((s, r) => s + r.transfer, 0), encoded: rows.reduce((s, r) => s + r.encoded, 0), decoded: rows.reduce((s, r) => s + r.decoded, 0),
           before_ready: { requests: rows.filter(r => r.end <= readyAt).length, transfer: rows.filter(r => r.end <= readyAt).reduce((s, r) => s + r.transfer, 0) },
           by_kind: by, biggest: rows.slice().sort((a, b) => b.encoded - a.encoded).slice(0, 15),
           last_before_ready: rows.filter(r => r.end <= readyAt).sort((a, b) => b.end - a.end).slice(0, 8),
           hosts: [...new Set(rs.map(r => new URL(r.name, location.href).host))] };
})`;

async function processes(browserCdp) {
  // resident memory of the browser's processes by type (ps, in KB): the renderer holds the page's heap and decoded
  // pictures, the GPU process the textures
  const out = {};
  try {
    const { processInfo } = await browserCdp.send("SystemInfo.getProcessInfo");
    for (const p of processInfo) {
      let rss = 0;
      try { rss = +execFileSync("ps", ["-o", "rss=", "-p", String(p.id)]).toString().trim() * 1024; } catch (e) {}
      const k = out[p.type] = out[p.type] || { count: 0, rss: 0 };
      k.count++; k.rss += rss;
    }
  } catch (e) { out.error = String(e.message || e); }
  return out;
}

// Where the memory is, by Chrome's own accounting (a memory-infra dump through the tracing domain): for the renderer
// and the GPU process, the bytes of each allocator's leaves, grouped by the first two parts of its name (malloc,
// partition_alloc/array_buffer: the page's typed arrays; v8; blink_gc; cc and discardable: decoded pictures Chrome keeps
// and may drop; skia; web_cache; canvas; gpu/...: textures and buffers on the card). Groups can overlap (malloc holds
// part of what skia and others report), so they are for telling which one moved, not for adding up.
async function breakdown(browserCdp) {
  const events = [], pieces = {}, onData = e => { for (const v of e.value) if (v.ph === "v") events.push(v); };
  browserCdp.on("Tracing.dataCollected", onData);
  try {
    await browserCdp.send("Tracing.start", { transferMode: "ReportEvents",
      traceConfig: { includedCategories: ["disabled-by-default-memory-infra"], excludedCategories: ["*"], memoryDumpConfig: { triggers: [] } } });
    await browserCdp.send("Tracing.requestMemoryDump", { levelOfDetail: "detailed" });
    const done = new Promise(res => browserCdp.once("Tracing.tracingComplete", res));
    await browserCdp.send("Tracing.end");
    await Promise.race([done, new Promise(res => setTimeout(res, 20000))]);
    const { processInfo } = await browserCdp.send("SystemInfo.getProcessInfo");
    const typeOf = Object.fromEntries(processInfo.map(p => [p.id, p.type])), out = {};
    for (const ev of events) {
      const type = typeOf[ev.pid], al = ev.args && ev.args.dumps && ev.args.dumps.allocators;
      if (!al || !/renderer|gpu/i.test(type || "")) continue;
      const names = Object.keys(al), groups = {}, which = /gpu/i.test(type) ? "gpu" : "renderer";
      const parents = new Set();
      for (const name of names) if (al[name].attrs && al[name].attrs.size) for (let i = name.lastIndexOf("/"); i > 0; i = name.lastIndexOf("/", i - 1)) parents.add(name.slice(0, i));
      for (const name of names) {
        const size = al[name].attrs && al[name].attrs.size;
        if (!size || parents.has(name)) continue;   // leaves only
        const parts = name.split("/"), key = parts[0] === "partition_alloc" ? parts.slice(0, 3).join("/").replace("partitions/", "") : parts[0] === "shared_memory" ? parts[0] : parts.slice(0, 2).join("/");
        const bytes = parseInt(size.value, 16);
        groups[key] = (groups[key] || 0) + bytes;
        // what a group is made of: how many pieces of each size (a 1024 x 1024 picture decoded is 4.2 MB), and the
        // name of its largest piece (addresses taken out), so a cache of decoded pictures shows as "140 x 4.2"
        const d = pieces[which + " " + key] = pieces[which + " " + key] || { sizes: {}, top: ["", 0] };
        const mb = bytes >= 1048576 ? MB(bytes) : 0;
        d.sizes[mb] = (d.sizes[mb] || 0) + 1;
        if (bytes > d.top[1]) d.top = [name.replace(/0x[0-9A-Fa-f]+/g, "0x").slice(0, 110), bytes];
      }
      const o = out[which] = out[which] || {};
      for (const [k, v] of Object.entries(groups)) o[k] = (o[k] || 0) + v;   // (every renderer process together)
    }
    const made = {};
    for (const k of Object.keys(out)) {
      const top = Object.entries(out[k]).filter(([, v]) => v >= 1048576).sort((a, b) => b[1] - a[1]).slice(0, 16);
      for (const [n, v] of top) if (v >= 64 * 1048576 && pieces[k + " " + n]) {
        const d = pieces[k + " " + n];
        made[k + " " + n] = { sizes: Object.entries(d.sizes).map(([mb, c]) => [+mb, c]).sort((a, b) => b[0] * b[1] - a[0] * a[1] || b[1] - a[1]).slice(0, 8), largest: d.top[0] };
      }
      out[k] = top.map(([n, v]) => [n, MB(v)]);
    }
    out.pieces = made;
    return out;
  } catch (e) { return { error: String(e.message || e).slice(0, 200) }; }
  finally { browserCdp.off("Tracing.dataCollected", onData); }
}

async function reading(label, page, cdp, browserCdp) {
  await cdp.send("HeapProfiler.collectGarbage").catch(() => {});
  await page.waitForTimeout(500);
  const m = Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.map(x => [x.name, x.value]));
  const tex = await page.evaluate("window.__texReport ? window.__texReport() : null");
  const dom = await page.evaluate(DOM_REPORT);
  const proc = await processes(browserCdp);
  const three = await page.evaluate("typeof renderer !== 'undefined' && renderer.info ? { textures: renderer.info.memory.textures, geometries: renderer.info.memory.geometries } : null").catch(() => null);
  const r = { label, js_heap_mb: MB(m.JSHeapUsedSize), js_heap_total_mb: MB(m.JSHeapTotalSize), dom_nodes: m.Nodes, listeners: m.JSEventListeners,
              textures: tex && { count: tex.count, mb: MB(tex.bytes), top: tex.top.map(t => `${t.w}x${t.h}${t.mips ? "+mips" : ""} ${MB(t.bytes)} MB`) },
              canvases_mb: MB(dom.canvases.bytes), canvases: dom.canvases.count, canvases_top: dom.canvases.top.map(c => `${c.id.slice(0, 24)} ${c.w}x${c.h}`),
              images: dom.images.count, images_decoded_mb: MB(dom.images.decodedBytes), three,
              renderer_rss_mb: proc.renderer ? MB(proc.renderer.rss) : null, gpu_rss_mb: proc.GPU ? MB(proc.GPU.rss) : (proc["gpu-process"] ? MB(proc["gpu-process"].rss) : null),
              browser_rss_mb: proc.browser ? MB(proc.browser.rss) : null, processes: proc };
  if (!env.NO_BREAKDOWN) r.breakdown = await breakdown(browserCdp);
  console.log(`  ${label.padEnd(10)} heap ${r.js_heap_mb} MB, textures ${r.textures ? r.textures.count + " = " + r.textures.mb : "?"} MB, canvases ${r.canvases_mb} MB, ` +
              `pictures ${r.images} = ${r.images_decoded_mb} MB decoded, renderer ${r.renderer_rss_mb} MB, GPU process ${r.gpu_rss_mb} MB`);
  for (const k of ["renderer", "gpu"]) if (r.breakdown && r.breakdown[k]) console.log(`    ${k} by allocator (MB): ` + r.breakdown[k].slice(0, 10).map(([n, v]) => `${n} ${v}`).join(", "));
  if (env.PIECES && r.breakdown && r.breakdown.pieces) for (const [k, d] of Object.entries(r.breakdown.pieces))
    console.log(`    ${k}: ` + d.sizes.map(([mb, c]) => `${c} x ${mb || "<1"}`).join(", ") + ` MB; largest ${d.largest}`);
  if (r.breakdown && r.breakdown.error) console.log("    no allocator breakdown: " + r.breakdown.error);
  return r;
}

async function coldLoad(k, last) {
  const args = env.SOFTWARE ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--ignore-gpu-blocklist", "--enable-gpu"];
  // (a page handed over from a file has no network address, so Chrome takes it for a public, insecure page and refuses
  // every request it makes to a private address, the Mini's 192.168.x or Tailscale's 100.x: Private Network Access.
  // The page then says it could not load the trajectory files. Those checks are off for such a run)
  if (env.PAGE_FILE) args.push("--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks");
  const br = await chromium.launch({ headless: !env.HEADED, channel: env.CHANNEL || undefined, args });
  const ctx = await br.newContext({ viewport: { width: +W, height: +H }, deviceScaleFactor: +DPR });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(String(e.message).slice(0, 200)));
  // (what the page itself warns about: a map or the sky that did not load, a fallback taken)
  const said = [];
  page.on("console", m => { if ((m.type() === "error" || m.type() === "warning") && said.length < 40) said.push(`${m.type()}: ${m.text().slice(0, 200)}`); });
  const cdp = await ctx.newCDPSession(page), browserCdp = await br.newBrowserCDPSession();
  await cdp.send("Performance.enable");
  if (env.NET) {
    const [ms, down, up] = env.NET.split(",").map(Number);
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: ms || 0, downloadThroughput: down ? down * 125000 : -1, uploadThroughput: up ? up * 125000 : -1 });
  }
  if (env.CPU) await cdp.send("Emulation.setCPUThrottlingRate", { rate: +env.CPU });
  if (env.HEADERS_FILE) {
    const extra = JSON.parse(fs.readFileSync(env.HEADERS_FILE, "utf8")), host = new URL(url).host;
    await page.route(u => u.host === host, r => r.continue({ headers: { ...r.request().headers(), ...extra } }));
  }
  if (env.THREE_DIR) {
    await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r =>
      r.fulfill({ path: `${env.THREE_DIR}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
    await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  }
  if (env.PAGE_FILE) {
    // (the document only: everything it asks for still comes from URL's server)
    const doc = new URL(url);
    await page.route(u => u.host === doc.host && u.pathname === doc.pathname, (r, req) =>
      req.resourceType() === "document" ? r.fulfill({ path: env.PAGE_FILE, contentType: "text/html; charset=utf-8" }) : r.fallback());
  }
  await page.addInitScript(hookTextures);
  await page.addInitScript(seen => { try { localStorage.clear(); if (seen) localStorage.setItem("cassini-welcome", "1"); } catch (e) {} },
                           env.SEEN === "1");
  const u = new URL(url); u.searchParams.set("t", T); u.searchParams.set("play", "0"); u.searchParams.set("speed", String(SPEED));
  const t0 = Date.now();
  await page.goto(u.href, { waitUntil: "commit" });
  await page.waitForFunction(READY, null, { timeout: 300000, polling: 50 });
  const readyMs = Date.now() - t0;
  const readyAt = await page.evaluate("performance.now()");
  // the first pictures in the camera windows (a .shot with a picture decoded), at most 20 s after the page is up
  const shotMs = await page.waitForFunction("[...document.querySelectorAll('.win .shot')].some(i => i.complete && i.naturalWidth > 0)", null, { timeout: 20000, polling: 50 })
    .then(() => Date.now() - t0).catch(() => null);
  if (env.SETTINGS) await page.evaluate(v => { for (const [k, x] of Object.entries(v)) cassiniSettings.set(k, x); }, JSON.parse(env.SETTINGS));
  await page.waitForTimeout(6000);   // what loads behind the first view (maps, the neighbours' months)
  const load = await page.evaluate(`(${LOAD_REPORT})(${readyAt})`);
  const main = (await cdp.send("Performance.getMetrics")).metrics;
  const metric = n => { const x = main.find(m => m.name === n); return x ? x.value : 0; };
  const run = { ready_ms: readyMs, first_picture_ms: shotMs, script_s: +metric("ScriptDuration").toFixed(2), layout_s: +metric("LayoutDuration").toFixed(2),
                task_s: +metric("TaskDuration").toFixed(2), load, errors, said };
  console.log(`load ${k + 1}: up in ${readyMs} ms, first picture ${shotMs ?? "none"} ms; ${load.before_ready.requests} requests and ${MB(load.before_ready.transfer)} MB before it was up, ` +
              `${load.requests} requests and ${MB(load.transfer)} MB in all; script ${run.script_s} s`);
  if (last) {
    console.log("memory:");
    run.memory = [await reading("loaded", page, cdp, browserCdp)];
    if (env.SHOT) { await atRest(page, "loaded"); await page.screenshot({ path: `${env.SHOT}-loaded.png` }); }
    if (PLAY_SECS > 0) {
      await page.evaluate(speed => { setSpeed(speed); setPlaying(true); }, +SPEED);
      await page.waitForTimeout(PLAY_SECS * 1000);
      await page.evaluate(() => setPlaying(false));
      await page.waitForTimeout(1500);
      run.memory.push(await reading("played", page, cdp, browserCdp));
    }
    const year = +T.slice(0, 4), jumps = (env.JUMPS || `${year}-02-10T06:00:00,${year}-07-20T18:00:00,${year}-11-05T03:00:00`).split(",").filter(j => j && j !== "none");
    for (const j of jumps) {
      await page.evaluate(t => { setPlaying(false); setTime(utcToEt(t)); if (typeof keepNowInView === "function") keepNowInView(); }, j).catch(e => errors.push("jump: " + String(e.message).slice(0, 120)));
      await page.waitForTimeout(6000);
    }
    if (jumps.length) run.memory.push(await reading("jumped", page, cdp, browserCdp));
    if (jumps.length && env.SHOT) { await atRest(page, "jumped"); await page.screenshot({ path: `${env.SHOT}-jumped.png` }); }
    if (SETTLE_SECS > 0 && run.memory.length > 1) {   // what stays once the page sits still: caches Chrome drops on its own are gone by then
      await page.waitForTimeout(SETTLE_SECS * 1000);
      run.memory.push(await reading("settled", page, cdp, browserCdp));
    }
  }
  await br.close();
  return run;
}

(async () => {
  const runs = [];
  for (let k = 0; k < RUNS; k++) runs.push(await coldLoad(k, k === RUNS - 1));
  const med = xs => { const s = xs.filter(x => x != null).sort((a, b) => a - b); return s.length ? s[s.length >> 1] : null; };
  const lastLoad = runs[runs.length - 1].load;
  const summary = { url: url.replace(/\?.*/, ""), t: T, net: env.NET || null, cpu: env.CPU || null, viewport: `${W}x${H}@${DPR}`,
    ready_ms: med(runs.map(r => r.ready_ms)), first_picture_ms: med(runs.map(r => r.first_picture_ms)), script_s: med(runs.map(r => r.script_s)),
    before_ready: { requests: lastLoad.before_ready.requests, mb: MB(lastLoad.before_ready.transfer) }, all: { requests: lastLoad.requests, mb: MB(lastLoad.transfer) },
    by_kind: Object.fromEntries(Object.entries(lastLoad.by_kind).map(([k, v]) => [k, { requests: v.requests, mb: MB(v.transfer), before_ready: v.before_ready }])),
    memory: runs[runs.length - 1].memory.map(m => ({ label: m.label, js_heap_mb: m.js_heap_mb, textures_mb: m.textures && m.textures.mb, canvases_mb: m.canvases_mb,
      images_decoded_mb: m.images_decoded_mb, renderer_rss_mb: m.renderer_rss_mb, gpu_rss_mb: m.gpu_rss_mb })) };
  fs.writeFileSync(out, JSON.stringify({ summary, runs }, null, 1));
  console.log("by kind (requests, MB sent, before the page was up):");
  for (const [k, v] of Object.entries(summary.by_kind).sort((a, b) => b[1].mb - a[1].mb)) console.log(`  ${k.padEnd(22)} ${String(v.requests).padStart(4)}  ${String(v.mb).padStart(6)} MB  ${v.before_ready}`);
  console.log(`SUMMARY up ${summary.ready_ms} ms, first picture ${summary.first_picture_ms} ms, script ${summary.script_s} s, ${summary.all.requests} requests ${summary.all.mb} MB; ` +
              summary.memory.map(m => `${m.label}: heap ${m.js_heap_mb} textures ${m.textures_mb} renderer ${m.renderer_rss_mb} gpu ${m.gpu_rss_mb} MB`).join("; "));
  const errs = [...new Set(runs.flatMap(r => r.errors))], said = [...new Set(runs.flatMap(r => r.said))];
  console.log(errs.length ? `PAGE ERRORS ${errs.length}:\n  ` + errs.slice(0, 12).join("\n  ") : "no page errors");
  if (said.length) console.log(`the console's warnings and errors (${said.length}):\n  ` + said.slice(0, 12).join("\n  "));
})().catch(e => { console.error(e); process.exit(1); });
