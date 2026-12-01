// Checks for the page's first load: that the first view no longer waits for files it does not show, and that the
// scene ends up the same as the page before the change draws it. Runs the built page (PAGE_FILE) against a running
// server's data, next to the page before the change (OLD_FILE, a built index.html of main).
//   npm i playwright-core
//   node first_load_checks.cjs URL OUT_DIR [held] [shape] [landing]      (all three by default)
//     URL       a server with the site's data (http://192.168.68.52:8765/ or a preview port)
//     OUT_DIR   where the screenshots go (new-*.png, old-*.png)
//   PAGE_FILE=path  the page under test (default: this checkout's web/cassini-os/index.html)
//   OLD_FILE=path   the page before the change; without it the held check runs on the new page alone and the two
//                   pictures checks are skipped
//   T=2013-06-26T12:00:00  the moment the held and shape checks open on (one the server has pictures for)
//   HOLD_MS=5000    how long the files the first view should not wait for are kept back
//   CHANNEL=chrome  the installed Google Chrome; SOFTWARE=1 SwiftShader and THREE_DIR=.../three/package (a cloud
//                   container); HEADED=1 shows the window
// Exit 1 when a check fails.
//   held     the neighbour months, the twelve shape models and the Huygens landing maps are kept back for HOLD_MS:
//            the new page is up before they come, with the month on screen alone, and takes the neighbours and the
//            models when they are let go; the landing maps are never asked for away from Titan. The old page, with
//            the same files kept back, is not up until they come.
//   shape    Hyperion close up (view=hyperion), its model kept back until the page is up: the moon is a sphere, then
//            takes its model; the picture then is the old page's, which had the model before its first view.
//   landing  Titan's landing site close up on January 14, 2005: the landing maps are asked for when the camera is
//            near, the map shows once they are in, and the picture is the old page's, which had them from the start.
let chromium;
try { ({ chromium } = require("playwright-core")); } catch (e) { ({ chromium } = require("playwright")); }
const fs = require("fs"), path = require("path");
const env = process.env, [url, outDir, ...asked] = process.argv.slice(2);
if (!url || !outDir) { console.error("node first_load_checks.cjs URL OUT_DIR [held] [shape] [landing]"); process.exit(2); }
const want = asked.length ? asked : ["held", "shape", "landing"];
const NEW = env.PAGE_FILE || path.resolve(__dirname, "..", "index.html"), OLD = env.OLD_FILE || null;
const T = env.T || "2013-06-26T12:00:00", HOLD = +(env.HOLD_MS || 5000), W = 1280, H = 800;
const READY = "(() => { try { return !!(document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && catalog.byCam && window.cassiniFeeds); } catch (e) { return false; } })()";
const KIND = u => /\/data\/months\//.test(u) ? "months" : /\.mesh\.b64\.txt/.test(u) ? "models" : /\/data\/huygens_map\//.test(u) ? "landing maps" : null;
fs.mkdirSync(outDir, { recursive: true });
let bad = 0;
const check = (ok, what) => { console.log(`  ${ok ? "ok" : "FAILED"}: ${what}`); if (!ok) bad++; };

// a page opened on a moment and view: file is the document, the rest comes from URL's server. keep(u) says which
// requests wait for free(); whole: the server's list of built years is not heard, so every moment can be opened
async function open(br, file, query, { keep = null, whole = false } = {}) {
  const ctx = await br.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const errors = [], seen = [], waiting = [];
  let free = null;
  const freed = new Promise(r => { free = r; });
  page.on("pageerror", e => errors.push(String(e.message).slice(0, 200)));
  page.on("request", r => { const k = KIND(r.url()); if (k) seen.push({ kind: k, url: r.url(), at: Date.now() }); });
  const doc = new URL(url);
  if (env.THREE_DIR) {
    await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r =>
      r.fulfill({ path: `${env.THREE_DIR}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
    await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  }
  // (and no picture is asked of the server: a moment outside its cache would have it make pictures)
  if (whole) await page.route(u => u.pathname.includes("/frames/"), r => r.fulfill({ status: 404, body: "" }));
  if (keep) await page.route(u => u.host === doc.host && keep(u.href), async r => { waiting.push(r.request().url()); await freed; await r.continue().catch(() => {}); });
  await page.route(u => u.host === doc.host && u.pathname === doc.pathname, (r, req) =>
    req.resourceType() === "document" ? r.fulfill({ path: file, contentType: "text/html; charset=utf-8" }) : r.fallback());
  await page.addInitScript(() => { try { localStorage.clear(); } catch (e) {} });
  // (where the page first asks for a landing map: printed when one is asked for that should not be)
  await page.addInitScript(() => {
    const d = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
    Object.defineProperty(HTMLImageElement.prototype, "src", { ...d, set(v) {
      if (!window.__landingMapFrom && /\/huygens_map\//.test(String(v))) window.__landingMapFrom = String(new Error().stack).split("\n").slice(2, 8).map(l => l.trim().replace(/\(?https?:\/\/[^)\s]*?(:\d+:\d+)\)?$/, "$1")).join(" < ");
      d.set.call(this, v);
    } });
  });
  const u = new URL(url);
  for (const [k, v] of Object.entries({ play: "0", speed: "3600", ...query })) u.searchParams.set(k, v);
  const t0 = Date.now();
  await page.goto(u.href, { waitUntil: "commit" });
  const up = ms => page.waitForFunction(READY, null, { timeout: ms, polling: 50 }).then(() => Date.now() - t0, () => null);
  return { page, ctx, errors, seen, waiting, t0, up, free: () => free(), close: () => ctx.close() };
}
const count = (list, kind) => list.filter(x => (x.kind || KIND(x)) === kind).length;
// how many pixels of two screenshots differ by more than 12 in a channel, and the largest difference
async function differ(page, a, b) {
  return page.evaluate(async ([a, b]) => {
    const px = async b64 => { const im = new Image(); im.src = "data:image/png;base64," + b64; await im.decode();
      const c = document.createElement("canvas"); c.width = im.width; c.height = im.height; const g = c.getContext("2d"); g.drawImage(im, 0, 0);
      return g.getImageData(0, 0, c.width, c.height); };
    const A = await px(a), B = await px(b);
    if (A.width !== B.width || A.height !== B.height) return { sizes: [A.width, A.height, B.width, B.height] };
    let n = 0, most = 0;
    for (let i = 0; i < A.data.length; i += 4) {
      const d = Math.max(Math.abs(A.data[i] - B.data[i]), Math.abs(A.data[i + 1] - B.data[i + 1]), Math.abs(A.data[i + 2] - B.data[i + 2]));
      if (d > 12) n++; if (d > most) most = d;
    }
    return { differing: n, of: A.width * A.height, most };
  }, [a.toString("base64"), b.toString("base64")]);
}
// the scene alone, the same from both pages: the interface hidden, the canvases kept
const SCENE_ONLY = `(() => { const s = document.createElement("style"); s.textContent = "body * { visibility: hidden !important; } #gl, #hud { visibility: visible !important; }"; document.head.appendChild(s); })()`;

(async () => {
  const args = env.SOFTWARE ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--ignore-gpu-blocklist", "--enable-gpu"];
  // (the pages are handed over from files, with no network address of their own: Chrome takes them for public pages
  // and refuses their requests to a private address, as load_memory.cjs explains. Those checks are off here)
  args.push("--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks");
  const br = await chromium.launch({ headless: !env.HEADED, channel: env.CHANNEL || undefined, args });

  if (want.includes("held")) {
    console.log(`held: neighbour months, shape models and landing maps kept back for ${HOLD} ms (${T})`);
    const month = T.slice(0, 7), keep = u => { const k = KIND(u); return !!k && !(k === "months" && u.includes(month)); };
    const p = await open(br, NEW, { t: T }, { keep });
    const upMs = await p.up(HOLD);
    const then = upMs === null ? null : await p.page.evaluate(() => ({ parts: activeYears.length, models: Object.keys(shapeGeom).length }));
    check(upMs !== null, `the new page is up while they are kept back (${upMs} ms)`);
    if (then) check(then.parts === 1 && then.models === 0, `with the month on screen alone and no model yet (${then.parts} part, ${then.models} models)`);
    check(count(p.waiting, "months") > 0 && count(p.waiting, "models") === 12, `the neighbours and the models were asked for behind it (${count(p.waiting, "months")} month files, ${count(p.waiting, "models")} models waiting)`);
    await p.page.waitForTimeout(Math.max(0, HOLD - (Date.now() - p.t0)));
    p.free();
    const after = await p.page.waitForFunction("activeYears.length > 1 && Object.keys(shapeGeom).length === 12", null, { timeout: 60000 })
      .then(() => p.page.evaluate(() => ({ parts: activeYears.length, models: Object.keys(shapeGeom).length })), () => null);
    check(!!after, `let go, the neighbours and the models come in (${after ? after.parts + " parts, " + after.models + " models" : "not within 60 s"})`);
    await p.page.waitForTimeout(3000);
    // (how far the camera is from the landing site, in the scene's units of 1000 km, and where the page asks: HMAP_ASK)
    const away = await p.page.evaluate(() => { if (!hmap) return null; hmap.group.updateWorldMatrix(true, false);
      return { d: camera.position.distanceTo(hmap.site.clone().applyMatrix4(hmap.group.matrixWorld)), ask: HMAP_ASK, waiting: !!hmap.ask }; });
    if (!away) check(false, "the page has a landing map (huygens.json)");
    else if (away.d > away.ask) {
      check(count(p.seen, "landing maps") === 0 && away.waiting, `the landing maps are not asked for away from Titan (${count(p.seen, "landing maps")} requests, the camera ${Math.round(away.d)} thousand km from the site, asked within ${away.ask})`);
      const from = await p.page.evaluate(() => window.__landingMapFrom || null);
      if (from) console.log(`    first asked from: ${from}`);
    }
    else console.log(`  not checked: at this moment the camera is ${Math.round(away.d)} thousand km from the landing site, within the ${away.ask} it asks at (${count(p.seen, "landing maps")} requests); pick another T`);
    check(p.errors.length === 0, p.errors.length ? "page errors: " + p.errors.join("; ") : "no page errors");
    await p.close();
    if (OLD) {
      const o = await open(br, OLD, { t: T }, { keep });
      const early = await o.up(HOLD);
      await o.page.waitForTimeout(Math.max(0, HOLD - (Date.now() - o.t0)));
      o.free();
      const late = early === null ? await o.up(60000) : early;
      console.log(`  the old page with the same files kept back: ${early === null ? `not up in ${HOLD} ms, up at ${late} ms once they came` : `up at ${early} ms`}; it asked for ${count(o.seen, "landing maps")} landing maps`);
      await o.close();
    }
  }

  if (want.includes("shape") && OLD) {
    console.log("shape: Hyperion close up, its model kept back until the page is up");
    const q = { t: T, view: "hyperion" };
    const p = await open(br, NEW, q, { keep: u => KIND(u) === "models" });
    const upMs = await p.up(60000);
    await p.page.waitForTimeout(2000);
    const before = await p.page.evaluate(() => ({ shape: meshes.HYPERION.shape, sphere: meshes.HYPERION.mesh.geometry.type }));
    check(upMs !== null && before.shape === false && before.sphere === "SphereGeometry", `up without the model: Hyperion is a sphere (${before.sphere}, shape ${before.shape})`);
    p.free();
    const took = await p.page.waitForFunction("meshes.HYPERION.shape === true && meshes.HYPERION.mesh.geometry === shapeGeom.HYPERION && meshes.HYPERION.mat.uniforms.shape.value === 1", null, { timeout: 30000 }).then(() => true, () => false);
    check(took, "the model in, Hyperion takes it");
    const o = await open(br, OLD, q);
    await o.up(60000);
    for (const x of [p, o]) { await x.page.waitForLoadState("networkidle").catch(() => {}); await x.page.waitForTimeout(4000); await x.page.evaluate(SCENE_ONLY); await x.page.waitForTimeout(500); }
    const a = await p.page.screenshot({ path: path.join(outDir, "new-hyperion.png") }), b = await o.page.screenshot({ path: path.join(outDir, "old-hyperion.png") });
    const d = await differ(p.page, a, b);
    // (to the pixel but for a few: at 369 pixels this once let through an orbit line cut short of the moon, hidden by
    // the lines layer's occluder still the sphere the moon was made as)
    check(d.differing !== undefined && d.differing <= 40, `the scene is the old page's (${JSON.stringify(d)})`);
    const occ = await p.page.evaluate(() => { let n = 0, same = 0; if (typeof hudScene !== "undefined" && hudScene !== scene) hudScene.traverse(o => { if (o.isMesh && o.geometry === meshes.HYPERION.mesh.geometry) same++; n++; }); return { n, same }; }).catch(() => null);
    if (occ && occ.n) check(occ.same === 1, `the lines layer hides lines behind the model, not the sphere (${occ.same} occluder with Hyperion's geometry)`);
    check(p.errors.length === 0, p.errors.length ? "page errors: " + p.errors.join("; ") : "no page errors");
    await p.close(); await o.close();
  }

  if (want.includes("landing") && OLD) {
    console.log("landing: Titan's landing site close up, January 14, 2005");
    const q = { t: "2005-01-14T11:30:00", view: "titan" };
    // the camera 300 km above the landing site, looking down at it (the same on both pages)
    const NEAR = `(() => { const tm = meshes.TITAN; hmap.group.updateMatrixWorld(); const site = hmap.site.clone().applyMatrix4(hmap.group.matrixWorld);
      const c = new THREE.Vector3(); tm.group.getWorldPosition(c); const up = site.clone().sub(c);
      controls.target.copy(site); camera.position.copy(site).add(up.normalize().multiplyScalar(0.3)); controls.update();
      return camera.position.distanceTo(site); })()`;
    const p = await open(br, NEW, q, { whole: true }), o = await open(br, OLD, q, { whole: true });
    const upMs = await p.up(60000); await o.up(60000);
    const atUp = count(p.seen, "landing maps");
    const shown = await p.page.waitForFunction("hmap && hmap.shown === true && hmap.group.visible", null, { timeout: 30000 }).then(() => true, () => false);
    check(upMs !== null && shown, `the map shows once its pictures are in (${count(p.seen, "landing maps")} asked for, ${atUp} of them before the page was up)`);
    const levels = await p.page.evaluate(() => hmap.group.children.slice(0, hmap.levels).filter(m => { const t = m.material.uniforms.map.value; return t && t.image && t.image.width > 0; }).length);
    const all = await p.page.evaluate(() => hmap.levels);
    check(levels === all && all > 0, `every level has its picture (${levels} of ${all})`);
    for (const x of [p, o]) { await x.page.waitForLoadState("networkidle").catch(() => {}); await x.page.waitForTimeout(3000); await x.page.evaluate(NEAR); await x.page.evaluate(SCENE_ONLY); await x.page.waitForTimeout(1500); await x.page.evaluate(NEAR); await x.page.waitForTimeout(500); }
    const a = await p.page.screenshot({ path: path.join(outDir, "new-landing.png") }), b = await o.page.screenshot({ path: path.join(outDir, "old-landing.png") });
    const d = await differ(p.page, a, b);
    check(d.differing !== undefined && d.differing <= d.of * 0.0005, `the scene is the old page's (${JSON.stringify(d)})`);
    check(p.errors.length === 0, p.errors.length ? "page errors: " + p.errors.join("; ") : "no page errors");
    await p.close(); await o.close();
  }

  await br.close();
  console.log(bad ? `${bad} FAILED` : "all ok");
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
