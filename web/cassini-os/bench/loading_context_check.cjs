// Check for the loading screen giving its WebGL context back: the screen's own markup, style and script (cut out of
// web/cassini-os/src/loading.html) in a small page with a stand-in #loading. Shown, the wireframe is drawn; hidden for
// DROP_AFTER, its context is let go and the canvas replaced; shown again, the wireframe is drawn again.
//   npm i playwright-core
//   node loading_context_check.cjs
//   CHANNEL=chrome  the installed Google Chrome; SOFTWARE=1 SwiftShader and THREE_DIR=.../three/package (a cloud
//                   container); HEADED=1 shows the window
// Exit 1 when a step fails.
let chromium;
try { ({ chromium } = require("playwright-core")); } catch (e) { ({ chromium } = require("playwright")); }
const fs = require("fs"), path = require("path"), http = require("http");
const env = process.env, REPO = path.resolve(__dirname, "..", "..", "..");
const MB = n => +(n / 1048576).toFixed(1);
const src = fs.readFileSync(path.join(REPO, "web/cassini-os/src/loading.html"), "utf8");
const PAGE = `<!doctype html><html><head><style>:root { --hudf: monospace; --neon: #3dff8f; --q-panel: #111; --q-line: #333; } body { margin: 0; background: #000; }</style></head>
<body><div id="app"><div id="loading"><div class="bar"></div></div></div>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/loaders/GLTFLoader.js"></script>
${src}
</body></html>`;

// the memory a process holds by allocator (Chrome's memory-infra dump), as load_memory.cjs reads it
async function held(cdp) {
  const chunks = [];
  const on = e => chunks.push(...e.value);
  cdp.on("Tracing.dataCollected", on);
  await cdp.send("Tracing.start", { transferMode: "ReportEvents", traceConfig: { includedCategories: ["disabled-by-default-memory-infra"], memoryDumpConfig: { triggers: [] } } });
  await cdp.send("Tracing.requestMemoryDump", { levelOfDetail: "detailed" }).catch(() => {});
  const done = new Promise(r => cdp.once("Tracing.tracingComplete", r));
  await cdp.send("Tracing.end"); await done;
  cdp.off("Tracing.dataCollected", on);
  const sums = {};
  for (const ev of chunks) {
    const allocs = ev.args && ev.args.dumps && ev.args.dumps.allocators;
    if (!allocs) continue;
    for (const [name, a] of Object.entries(allocs)) {
      if (!/^gpu\/(gl|angle|shared_images|mapped_memory)|^webgl|^gpu\/transfer/.test(name) || !a.attrs || !a.attrs.size) continue;
      const top = name.split("/").slice(0, 2).join("/");
      if (name.split("/").length <= 3) sums[top] = Math.max(sums[top] || 0, parseInt(a.attrs.size.value, 16));
    }
  }
  return Object.fromEntries(Object.entries(sums).map(([k, v]) => [k, MB(v)]).filter(([, v]) => v >= 1).sort((a, b) => b[1] - a[1]));
}

(async () => {
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, "http://x");
    if (u.pathname === "/") { res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" }); return res.end(PAGE); }
    if (u.pathname === "/data/models/cassini.glb.b64.txt") { res.writeHead(200, { "Content-Type": "text/plain" }); return fs.createReadStream(path.join(REPO, "web/replay/data/models/cassini.glb.b64.txt")).pipe(res); }
    res.writeHead(404); res.end();
  }).listen(0);
  const port = server.address().port;
  const args = env.SOFTWARE ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--ignore-gpu-blocklist", "--enable-gpu"];
  const br = await chromium.launch({ headless: !env.HEADED, channel: env.CHANNEL || undefined, args });
  const page = await br.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e.message)));
  if (env.THREE_DIR) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r =>
    r.fulfill({ path: `${env.THREE_DIR}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  const cdp = await br.newBrowserCDPSession();
  let bad = 0;
  const check = (ok, what) => { console.log(`  ${ok ? "ok" : "FAILED"}: ${what}`); if (!ok) bad++; };
  // the wireframe's lit pixels in a screenshot of the canvas (green lines on nothing)
  const lit = async () => {
    const png = await page.locator("#loadscreen canvas").screenshot();
    return page.evaluate(async b64 => {
      const im = new Image(); im.src = "data:image/png;base64," + b64; await im.decode();
      const c = document.createElement("canvas"); c.width = im.width; c.height = im.height;
      const g = c.getContext("2d"); g.drawImage(im, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 1] > 90 && d[i + 1] > d[i] + 30) n++;
      return n;
    }, png.toString("base64"));
  };
  await page.goto(`http://127.0.0.1:${port}/`);
  await page.waitForFunction("!document.getElementById('loadscreen').hidden", null, { timeout: 10000 });
  await page.evaluate(() => { const cv = document.querySelector("#loadscreen canvas"); cv.__first = true; window.__gl = cv.getContext("webgl2") || cv.getContext("webgl"); });
  await page.waitForTimeout(2500);
  const first = await lit();
  console.log("shown:");
  check(first > 500, `the wireframe is drawn (${first} lit pixels)`);
  const shownHeld = await held(cdp);
  console.log("    the graphics memory held: " + JSON.stringify(shownHeld));

  await page.evaluate(() => { document.getElementById("loading").hidden = true; });
  await page.waitForFunction("document.getElementById('loadscreen').hidden", null, { timeout: 10000 });
  console.log("hidden:");
  check(await page.evaluate(() => document.querySelector("#loadscreen canvas").__first === true && !window.__gl.isContextLost()), "its context is kept at first (a jump a moment later shows it again at once)");
  await page.waitForTimeout(6500);
  const after = await page.evaluate(() => ({ lost: window.__gl.isContextLost(), fresh: document.querySelector("#loadscreen canvas").__first !== true,
    canvases: document.querySelectorAll("#loadscreen canvas").length, size: [document.querySelector("#loadscreen canvas").width, document.querySelector("#loadscreen canvas").height] }));
  check(after.lost, "after it has been hidden a while its context is let go");
  check(after.fresh && after.canvases === 1 && after.size[0] === 1368 && after.size[1] === 720, `a new canvas of the same size stands in its place (${after.size.join(" x ")})`);
  await page.evaluate(() => { window.__gl = null; });
  const hiddenHeld = await held(cdp);
  console.log("    the graphics memory held: " + JSON.stringify(hiddenHeld));

  await page.evaluate(() => { document.getElementById("loading").hidden = false; });
  await page.waitForFunction("!document.getElementById('loadscreen').hidden", null, { timeout: 10000 });
  await page.waitForTimeout(2000);
  const again = await lit();
  console.log("shown again:");
  check(again > 500, `the wireframe is drawn again (${again} lit pixels, ${first} the first time)`);
  // shown again before the wait is over: the same canvas and context
  await page.evaluate(() => { const cv = document.querySelector("#loadscreen canvas"); cv.__second = true; document.getElementById("loading").hidden = true; });
  await page.waitForFunction("document.getElementById('loadscreen').hidden", null, { timeout: 10000 });
  await page.waitForTimeout(1500);
  await page.evaluate(() => { document.getElementById("loading").hidden = false; });
  await page.waitForTimeout(6500);
  check(await page.evaluate(() => document.querySelector("#loadscreen canvas").__second === true), "shown again before the wait is over, it keeps its canvas and context");
  check((await lit()) > 500, "and is still drawn");
  check(errors.length === 0, errors.length ? "page errors: " + errors.join("; ") : "no page errors");
  await br.close(); server.close();
  console.log(bad ? `${bad} FAILED` : "all ok");
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
