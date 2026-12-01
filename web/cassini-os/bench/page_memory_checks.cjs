// Checks for the page's memory savings: that each one puts the same pixels where the old way did, and what the
// browser keeps afterwards. It runs the page's own code (cut out of web/replay/index.html and
// web/cassini-os/src/colour-smooth.html), next to the old way written out here, in a small page of its own.
//   npm i playwright-core
//   node page_memory_checks.cjs [sky] [pictures] [maps]         (all three by default)
//   SKY=path/to/sky_8k.webp     the sky map sent to the graphics card whole and in strips (default: the repo's
//                               web/replay/data/textures/sky/sky_8k.webp)
//   MAP=path/to/a 2k map        (default: web/replay/data/textures/2k/saturn.webp)
//   PICTURES=a.webp,b.webp      pictures read both ways (default: 40 made in the page, 1024 px, with transparency)
//   CHANNEL=chrome  the installed Google Chrome; SOFTWARE=1 SwiftShader and THREE_DIR=.../three/package (a cloud
//                   container); HEADED=1 shows the window
// Exit 1 when a check's pixels differ.
//   sky       the map's every pixel on the card, and three of its mipmaps, read back through a render target and
//             summed; the page's longest stall while it went up; the upload buffers the browser still holds
//   pictures  getImageData's bytes of each picture, drawn from the <img> and through the ImageBitmap; how many decoded
//             pictures the browser keeps after each way
//   maps      a surface map's pixels on the card with its decoded copy kept and given back (build.py's loadTexture)
let chromium;
try { ({ chromium } = require("playwright-core")); } catch (e) { ({ chromium } = require("playwright")); }
const fs = require("fs"), path = require("path"), http = require("http");
const env = process.env, REPO = path.resolve(__dirname, "..", "..", "..");
const want = process.argv.slice(2).length ? process.argv.slice(2) : ["sky", "pictures", "maps"];
const MB = n => +(n / 1048576).toFixed(1);

// ---------- the page's own code ----------
function cut(file, from, to) {
  const s = fs.readFileSync(path.join(REPO, file), "utf8"), a = s.indexOf(from);
  if (a < 0) throw new Error(`${file}: no "${from}"`);
  const b = s.indexOf(to, a);
  if (b < 0) throw new Error(`${file}: no "${to}" after "${from}"`);
  return s.slice(a, b + to.length);
}
const SKY_CODE = () => cut("web/replay/index.html", "const SKY_STRIP = ", "\n}\n") + cut("web/replay/index.html", "async function skyInStrips(url) {", "\n}\n");
const PIXELS_CODE = () => cut("web/cassini-os/src/colour-smooth.html", "  async function pixels(im) {", "\n  }\n");
const LOADER_CODE = () => { const b = fs.readFileSync(path.join(REPO, "web/cassini-os/src/build.py"), "utf8"), a = b.indexOf("const bitmapLoader = "), z = b.indexOf('\n""")', a); if (a < 0 || z < 0) throw new Error("build.py: no loadTexture"); return b.slice(a, z); };

// every pixel of a texture level, read back through a render target in tiles: an Adler-32 of its bytes
const SUM = `
function texSum(renderer, t, W, H, level) {
  const T = 1024, w0 = Math.max(1, W >> level), h0 = Math.max(1, H >> level);
  const rt = new THREE.WebGLRenderTarget(T, T, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false });
  const m = new THREE.ShaderMaterial({ uniforms: { map: { value: t }, off: { value: new THREE.Vector2() }, lod: { value: level } },
    vertexShader: "void main(){ gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: "uniform sampler2D map; uniform vec2 off; uniform float lod; void main(){ gl_FragColor = texelFetch(map, ivec2(floor(gl_FragCoord.xy) + off), int(lod)); }" });
  const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m), sc = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  q.frustumCulled = false; sc.add(q);
  const buf = new Uint8Array(T * T * 4); let a = 1, b = 0;
  for (let y = 0; y < h0; y += T) for (let x = 0; x < w0; x += T) {
    m.uniforms.off.value.set(x, y); renderer.setRenderTarget(rt); renderer.render(sc, cam);
    renderer.readRenderTargetPixels(rt, 0, 0, T, T, buf);
    const w = Math.min(T, w0 - x), h = Math.min(T, h0 - y);
    for (let j = 0; j < h; j++) for (let i = 0; i < w * 4; i++) { a = (a + buf[j * T * 4 + i]) % 65521; b = (b + a) % 65521; }
  }
  renderer.setRenderTarget(null); rt.dispose(); m.dispose();
  return w0 + "x" + h0 + ":" + (((b << 16) | a) >>> 0).toString(16);
}`;
const HEAD = `<!doctype html><html><body style="margin:0;background:#000"><canvas id="gl" width="1280" height="720"></canvas>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script><script>
const Q = new URLSearchParams(location.search), way = Q.get("way");
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true });
const texLoader = new THREE.TextureLoader();
let longest = 0, last = performance.now();
(function tick() { const n = performance.now(); longest = Math.max(longest, n - last); last = n; if (!window.done) requestAnimationFrame(tick); })();
${SUM}`;
const PAGES = {
  sky: () => HEAD + `
${SKY_CODE()}
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1280 / 720, 0.1, 100);
const mat = new THREE.ShaderMaterial({ uniforms: { map: { value: null } }, side: THREE.DoubleSide, depthTest: false, depthWrite: false,
  vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: "uniform sampler2D map; varying vec2 vUv; void main(){ gl_FragColor = vec4(texture2D(map, vUv).rgb, 1.0); }" });
const sky = new THREE.Mesh(new THREE.SphereGeometry(50, 96, 48), mat); sky.visible = false; scene.add(sky);
renderer.setAnimationLoop(() => renderer.render(scene, camera));
const t0 = performance.now();
function up(t) {
  mat.uniforms.map.value = t; sky.visible = true;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const W = t.image.width, H = t.image.height;
    window.result = { way, strips_ok: skyStripsOk(), size: W + "x" + H, ms: Math.round(performance.now() - t0), longest_stall_ms: Math.round(longest),
                      sums: [0, 1, 3, 6].map(l => texSum(renderer, t, W, H, l)) };
    window.done = true;
  }));
}
if (way === "strips") skyInStrips("/file/sky").then(up, e => { window.result = { error: String(e) }; window.done = true; });
else texLoader.load("/file/sky", t => { t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); up(t); });
</script></body></html>`,
  maps: () => HEAD + `
${LOADER_CODE()}
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1280 / 720, 0.1, 100); camera.position.z = 3;
const mat = new THREE.ShaderMaterial({ uniforms: { map: { value: null } },
  vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: "uniform sampler2D map; varying vec2 vUv; void main(){ gl_FragColor = vec4(texture2D(map, vUv).rgb, 1.0); }" });
scene.add(new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), mat));
renderer.setAnimationLoop(() => renderer.render(scene, camera));
const shown = t => {
  t.anisotropy = renderer.capabilities.getMaxAnisotropy(); t.wrapS = THREE.RepeatWrapping; mat.uniforms.map.value = t;
  const W = t.image.width, H = t.image.height;
  // (three frames on: the map is on the card, and where the page gives its decoded copy back, it has)
  let n = 0; (function wait() { if (++n < 4) return requestAnimationFrame(wait);
    window.result = { way, size: W + "x" + H, size_after: t.image.width + "x" + t.image.height, kept: typeof ImageBitmap !== "undefined" && t.image instanceof ImageBitmap,
                      sums: [0, 1, 3].map(l => texSum(renderer, t, W, H, l)) };
    window.done = true; })();
};
if (way === "given-back") loadTexture("/file/map", shown, e => { window.result = { error: String(e) }; window.done = true; });
else new THREE.ImageBitmapLoader().setOptions({ imageOrientation: "flipY", premultiplyAlpha: "none" }).load("/file/map", bmp => { const t = new THREE.CanvasTexture(bmp); t.flipY = false; shown(t); });
</script></body></html>`,
  pictures: () => `<!doctype html><html><body style="margin:0;background:#000"><script>
const Q = new URLSearchParams(location.search), way = Q.get("way"), N = +(Q.get("n") || 40), files = +(Q.get("files") || 0);
${PIXELS_CODE()}
// the old way: the <img> drawn straight into the main-memory canvas
function pixelsOld(im) {
  const W = im.naturalWidth || im.width, H = im.naturalHeight || im.height;
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(im, 0, 0);
  return { c, g, W, H, img: g.getImageData(0, 0, W, H) };
}
function adler(d) { let a = 1, b = 0; for (let i = 0; i < d.length; i++) { a = (a + d[i]) % 65521; b = (b + a) % 65521; } return (((b << 16) | a) >>> 0).toString(16); }
// a picture like the page's: a lit, banded disk with a soft transparent edge on empty sky, each one different
async function made(i) {
  const S = 1024, c = document.createElement("canvas"); c.width = c.height = S;
  const g = c.getContext("2d"), gr = g.createRadialGradient(S / 2 + i, S / 2, S * 0.1, S / 2, S / 2, S * 0.45);
  gr.addColorStop(0, "rgba(" + [200 + i, 170, 120 - i] + ",1)"); gr.addColorStop(0.8, "rgba(" + [90, 120 + i, 160] + ",0.9)"); gr.addColorStop(1, "rgba(20,30,60,0)");
  g.fillStyle = gr; g.fillRect(0, 0, S, S);
  for (let y = i % 7; y < S; y += 7) { g.fillStyle = "rgba(255,255,255," + (0.05 + 0.3 * ((y * 31 + i) % 17) / 17) + ")"; g.fillRect(0, y, S, 2); }
  return URL.createObjectURL(await new Promise(r => c.toBlob(r, i % 2 ? "image/png" : "image/webp", 0.9)));
}
const load = url => new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = url; });
(async () => {
  const sums = [];
  for (let i = 0; i < (files || N); i++) {
    const im = await load(files ? "/file/picture" + i : await made(i));
    const px = way === "bitmap" ? await pixels(im) : pixelsOld(im);
    sums.push(px.W + "x" + px.H + ":" + adler(px.img.data));
    await new Promise(r => setTimeout(r, 20));
  }
  window.result = { way, pictures: sums.length, sums };
  window.done = true;
})();
</script></body></html>`,
};

// what the browser's own accounting says the page's process and the GPU process hold (a memory-infra dump)
async function held(browserCdp) {
  const events = [], onData = e => { for (const v of e.value) if (v.ph === "v") events.push(v); };
  browserCdp.on("Tracing.dataCollected", onData);
  await browserCdp.send("Tracing.start", { transferMode: "ReportEvents",
    traceConfig: { includedCategories: ["disabled-by-default-memory-infra"], excludedCategories: ["*"], memoryDumpConfig: { triggers: [] } } });
  await browserCdp.send("Tracing.requestMemoryDump", { levelOfDetail: "detailed" });
  const done = new Promise(res => browserCdp.once("Tracing.tracingComplete", res));
  await browserCdp.send("Tracing.end");
  await Promise.race([done, new Promise(res => setTimeout(res, 20000))]);
  browserCdp.off("Tracing.dataCollected", onData);
  const { processInfo } = await browserCdp.send("SystemInfo.getProcessInfo"), typeOf = Object.fromEntries(processInfo.map(p => [p.id, p.type]));
  const out = { renderer: {}, gpu: {}, decoded_pictures_kept: 0 };
  for (const ev of events) {
    const al = ev.args && ev.args.dumps && ev.args.dumps.allocators, type = typeOf[ev.pid];
    if (!al || !/renderer|gpu/i.test(type || "")) continue;
    const o = out[/gpu/i.test(type) ? "gpu" : "renderer"], names = Object.keys(al), parents = new Set();
    for (const n of names) if (al[n].attrs && al[n].attrs.size) for (let i = n.lastIndexOf("/"); i > 0; i = n.lastIndexOf("/", i - 1)) parents.add(n.slice(0, i));
    for (const n of names) {
      const size = al[n].attrs && al[n].attrs.size;
      if (!size || parents.has(n)) continue;
      const bytes = parseInt(size.value, 16), k = /^(shared_memory|discardable)/.test(n) ? n.split("/")[0] : n.split("/").slice(0, 2).join("/");
      if (/^(gpu\/mapped_memory|gpu\/transfer|shared_memory|cc\/image_memory|malloc\/allocated_objects|discardable)/.test(k)) o[k] = (o[k] || 0) + bytes;
      if (/renderer/i.test(type) && n.startsWith("cc/image_memory") && bytes >= 1048576) out.decoded_pictures_kept++;
    }
  }
  for (const k of ["renderer", "gpu"]) out[k] = Object.fromEntries(Object.entries(out[k]).filter(([, v]) => v >= 1048576).map(([n, v]) => [n, MB(v)]));
  return out;
}

(async () => {
  const sky = env.SKY || path.join(REPO, "web/replay/data/textures/sky/sky_8k.webp"), map = env.MAP || path.join(REPO, "web/replay/data/textures/2k/saturn.webp");
  const pictures = (env.PICTURES || "").split(",").filter(Boolean);
  const files = { "/file/sky": sky, "/file/map": map, ...Object.fromEntries(pictures.map((p, i) => ["/file/picture" + i, p])) };
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, "http://x");
    if (PAGES[u.pathname.slice(1)]) { res.writeHead(200, { "Content-Type": "text/html" }); return res.end(PAGES[u.pathname.slice(1)]()); }
    const f = files[u.pathname];
    if (!f || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": /\.png$/.test(f) ? "image/png" : /\.jpe?g$/.test(f) ? "image/jpeg" : "image/webp", "Cache-Control": "max-age=600" });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const run = async (page_, query, settle = 6000) => {
    const args = env.SOFTWARE ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--ignore-gpu-blocklist", "--enable-gpu"];
    const br = await chromium.launch({ headless: !env.HEADED, channel: env.CHANNEL || undefined, args });
    try {
      const page = await br.newPage({ viewport: { width: 1280, height: 720 } });
      const errors = []; page.on("pageerror", e => errors.push(String(e.message).slice(0, 200)));
      if (env.THREE_DIR) await page.route("**/three@0.128.0/**", r => r.fulfill({ path: `${env.THREE_DIR}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
      await page.goto(`${base}/${page_}?${query}`);
      await page.waitForFunction("window.done", null, { timeout: 180000 });
      const result = await page.evaluate("window.result");
      await page.waitForTimeout(settle);   // what is still held once the page sits still
      return { ...result, errors, held: await held(await br.newBrowserCDPSession()) };
    } finally { await br.close(); }
  };
  let bad = 0;
  const same = (what, a, b) => { const ok = JSON.stringify(a) === JSON.stringify(b); console.log(`  ${ok ? "same" : "DIFFERENT"}: ${what}`); if (!ok) { bad++; console.log("    ", JSON.stringify(a), "\n    ", JSON.stringify(b)); } };
  const line = r => r.error ? "error " + r.error : JSON.stringify({ ...r, sums: undefined, held: undefined, errors: r.errors && r.errors.length ? r.errors : undefined });
  if (want.includes("sky")) {
    if (!fs.existsSync(sky)) { console.log(`sky: no ${sky} (SKY=path)`); bad++; }
    else {
      console.log("sky map " + sky);
      const a = await run("sky", "way=whole"), b = await run("sky", "way=strips");
      for (const r of [a, b]) console.log(`  ${r.way}: ${line(r)}\n    page holds ${JSON.stringify(r.held.renderer)}; GPU process holds ${JSON.stringify(r.held.gpu)}`);
      same("the map's pixels on the card and its mipmaps (levels 0, 1, 3, 6), whole and in strips", a.sums, b.sums);
      if (!b.strips_ok) console.log("  (this browser does not take the strips: the page loads the map whole here)");
    }
  }
  if (want.includes("maps")) {
    if (!fs.existsSync(map)) { console.log(`maps: no ${map} (MAP=path)`); bad++; }
    else {
      console.log("surface map " + map);
      const a = await run("maps", "way=kept"), b = await run("maps", "way=given-back");
      for (const r of [a, b]) console.log(`  ${r.way}: ${line(r)}\n    page holds ${JSON.stringify(r.held.renderer)}`);
      same("the map's pixels on the card and its mipmaps (levels 0, 1, 3), its decoded copy kept and given back", a.sums, b.sums);
      same("the size the texture reports after the copy is given back (coverage.html reads it)", b.size, b.size_after);
      if (b.kept) { console.log("  DIFFERENT: the decoded copy is still held"); bad++; }
    }
  }
  if (want.includes("pictures")) {
    console.log(pictures.length ? `pictures: ${pictures.length} given` : "pictures: 40 made in the page");
    const q = pictures.length ? `files=${pictures.length}` : "n=40";
    const a = await run("pictures", "way=img&" + q), b = await run("pictures", "way=bitmap&" + q);
    for (const r of [a, b]) console.log(`  ${r.way}: ${r.pictures} read; decoded pictures the browser still holds: ${r.held.decoded_pictures_kept}; page holds ${JSON.stringify(r.held.renderer)}`);
    same("every picture's bytes as getImageData gives them, drawn from the <img> and through the ImageBitmap", a.sums, b.sums);
  }
  server.close();
  console.log(bad ? `${bad} check(s) failed` : "all the same");
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
