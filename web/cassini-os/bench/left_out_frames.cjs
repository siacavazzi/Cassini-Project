// A pass played as a movie (or a mosaic movie) must not flip between its movie and the plain frame, frame to frame.
// It did on the public site at the plume passes Sam watched (2010-12-20 142EN PLMHPHR001 at 60x, 2017-04-27 271EN
// PLUME001 at 600x): the repeat exposures a pass leaves out of its frames (obs_mosaic.units, stacked into the frame
// before them) have no picture of their own there (publish.pass_units publishes a pass's own frames), so each one's
// movie address was a 404, the window put up the plain frame and held the whole pass "cold" for two seconds.
//
// This serves the page under test and passes everything else to a frame server (UPSTREAM), answering 404 where the
// public site has no picture: a movie, rolling or mosaic picture (/frames/mosaic/<id>.webp, the pass's mosaic at a
// frame) of a frame its pass's list (/frames/movie/<id>.json) leaves out. It plays each moment (pause: 1 lands paused)
// and fails on (a) any such picture asked for a left-out frame, or (b) the main
// camera window showing a plain frame (/frames/processed/) while the pass plays as a movie, past its first frame, or
// (c) any window putting up another picture between two movie pictures at most 180 s of mission time apart (the
// public page's flip: there the pass's colour table places no left-out frame, so it showed the plain frame or colour
// set without asking the movie at all).
//   npm i playwright-core
//   node left_out_frames.cjs INDEX.html UPSTREAM [MOMENTS.json]     exits 1 on either defect
//   INDEX may be a public build's folder (build.py --public --frames http://127.0.0.1:PORT --out DIR): its files are
//   served too, and PORT=<that port> makes this listen where the build sends its pictures
//   MOMENTS.json: [{"t": "2010-12-20T15:30:00", "speed": 60, "seconds": 40, "movie": 1}, ...] (movie: in movie mode;
//   default: the two plume moments at Sam's times and around them, and Earth Smiled's WAC mosaic at its repeat)
//   CHANNEL=chrome  use the installed Google Chrome; SOFTWARE=1  SwiftShader (cloud containers)
const { chromium } = require("playwright-core");
const http = require("http"), fs = require("fs");
const [index, upstream, momentsFile] = process.argv.slice(2), env = process.env;
const MOMENTS = momentsFile ? JSON.parse(fs.readFileSync(momentsFile, "utf8")) : [
  { t: "2010-12-20T15:30:00", speed: 60, seconds: 40, pass: "142EN PLMHPHR001 NAC (colour sets, repeated IR3/UV3)" },
  { t: "2010-12-20T15:37:05", speed: 60, seconds: 20, pass: "142EN PLMHPHR001 NAC, Sam's time" },
  { t: "2017-04-27T20:48:42", speed: 600, seconds: 30, pass: "271EN PLUME001 NAC (clear pairs 46 s apart), Sam's link" },
  { t: "2017-04-27T20:39:30", speed: 600, seconds: 10, pass: "271EN PLUME001 NAC, opening on a left-out frame" },
  { t: "2013-07-19T22:38:55", speed: 60, seconds: 20, pause: 1, pass: "Earth Smiled 195RI HIPHASEC001 WAC mosaic, paused on left-out W1752968082_1" },
  { t: "2013-07-19T22:37:30", speed: 60, seconds: 30, pass: "Earth Smiled WAC mosaic, playing over W1752968082_1" },
];
const path = require("path"), folder = fs.statSync(index).isDirectory() ? index : null;
const page0 = fs.readFileSync(folder ? path.join(folder, "index.html") : index), up = upstream.replace(/\/$/, "");
const TYPES = { ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".glb": "model/gltf-binary", ".txt": "text/plain" };
const lists = new Map(), asked = [];
function get(url) {
  return new Promise(res => http.get(url, r => { const b = []; r.on("data", c => b.push(c)); r.on("end", () => res({ status: r.statusCode, headers: r.headers, body: Buffer.concat(b) })); }).on("error", () => res({ status: 502, headers: {}, body: Buffer.alloc(0) })));
}
async function listed(id) {
  if (!lists.has(id)) {
    const r = await get(`${up}/frames/movie/${id}.json`);
    let ids = null;
    try { ids = new Set(JSON.parse(r.body).frames.map(f => f[0])); } catch (e) {}
    for (const i of ids || []) lists.set(i, true);
    if (!lists.has(id)) lists.set(id, !ids);
  }
  return lists.get(id);
}
const server = http.createServer(async (q, s) => {
  if (q.url === "/" || q.url.startsWith("/?")) { s.writeHead(200, { "Content-Type": "text/html" }); return s.end(page0); }
  // a public build's own files (vendor/, data/, ...): from its folder
  const own = folder && !q.url.startsWith("/frames/") && path.join(path.resolve(folder), decodeURIComponent(q.url.split("?")[0]));
  if (own && own.startsWith(path.resolve(folder)) && fs.existsSync(own) && fs.statSync(own).isFile()) {
    s.writeHead(200, { "Content-Type": TYPES[path.extname(own)] || "application/octet-stream", "Access-Control-Allow-Origin": "*" }); return s.end(fs.readFileSync(own));
  }
  const m = /^\/frames\/(?:movie|mosaic)\/([^/.]+)\.webp/.exec(q.url);
  if (m && !q.url.includes("warm=1") && !(await listed(m[1]))) {
    asked.push(q.url);
    s.writeHead(404, { "Access-Control-Allow-Origin": "*" }); return s.end("No picture published at this address\n");
  }
  const r = await get(up + q.url), h = {};
  for (const k of ["content-type", "x-movie", "x-center", "cache-control", "access-control-allow-origin", "access-control-expose-headers"]) if (r.headers[k]) h[k] = r.headers[k];
  h["access-control-allow-origin"] = "*";
  s.writeHead(r.status, h); s.end(r.body);
});
(async () => {
  await new Promise(res => server.listen(+(env.PORT || 0), "127.0.0.1", res));
  const base = `http://127.0.0.1:${server.address().port}`;
  const args = ["--ignore-gpu-blocklist"];
  if (env.SOFTWARE) args.push("--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader");
  const br = await chromium.launch({ channel: env.CHANNEL || undefined, executablePath: env.EXE || undefined, args });
  const out = [];
  for (const mo of MOMENTS) {
    asked.length = 0;
    const ctx = await br.newContext({ viewport: { width: 1600, height: 1000 } });
    const page = await ctx.newPage();
    await page.addInitScript(() => { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 })); });
    await page.goto(`${base}/?t=${mo.t}&speed=${mo.speed}&play=${mo.pause ? 0 : 1}&welcome=0&tour=0${mo.movie ? "&movie=1" : ""}`);
    await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 180000, polling: 200 });
    // every picture the camera windows put up, with the kind tag they show
    await page.evaluate(() => {
      window.__shown = []; const last = new Map();
      const tick = () => {
        for (const card of document.querySelectorAll(".camwin")) {
          const shot = card.querySelector("img.shot");
          if (!shot || !shot.dataset.src) continue;
          const v = shot.dataset.src, tag = (card.querySelector(".kindtag") || {}).textContent || "";
          if (last.get(card) !== v) { last.set(card, v); window.__shown.push({ win: card.id, src: v, tag, utc: new Date(etToMs(state.et)).toISOString() }); }
        }
        requestAnimationFrame(tick);
      };
      tick();
    });
    await page.waitForTimeout(mo.seconds * 1000);
    const shown = await page.evaluate(() => window.__shown);
    await ctx.close();
    // (b): a frame of a movie pass put up as the plain frame (the window says it is still steadying the movie) in a
    // window that played a movie frame before it
    const plain = [], movieSeen = new Set();
    for (const x of shown) {
      if (/\/frames\/movie\//.test(x.src)) movieSeen.add(x.win);
      else if (movieSeen.has(x.win) && /\/frames\/processed\//.test(x.src) && /STEADYING|MOSAIC MOVIE|PREPARING/.test(x.tag)) plain.push(x);
    }
    // (c): any other picture (plain frame, colour set) put up between two movie pictures of a window that are at most
    // FLIP_GAP s of mission time apart: the public page did this without a 404, its pass table placing no left-out frame
    const FLIP_GAP = 180, isMovie = x => /\/frames\/movie\//.test(x.src), flips = [];
    for (const win of new Set(shown.map(x => x.win))) {
      const w = shown.filter(x => x.win === win);
      for (let i = 1; i < w.length - 1; i++) {
        if (isMovie(w[i])) continue;
        let a = i - 1, b = i + 1;
        while (b < w.length && !isMovie(w[b])) b++;
        if (!isMovie(w[a]) || b >= w.length) continue;
        if ((Date.parse(w[b].utc) - Date.parse(w[a].utc)) / 1000 <= FLIP_GAP) flips.push(w[i]);
      }
    }
    const ok = !asked.length && !plain.length && !flips.length;
    out.push({ moment: mo.t, speed: mo.speed, pass: mo.pass || "", pictures: shown.length, leftOutAsked: asked.length, plainAfterMovie: plain.length,
               flips: flips.length, examples: { asked: asked.slice(0, 3), plain: plain.slice(0, 3), flips: flips.slice(0, 3) }, ok });
  }
  await br.close(); server.close();
  const ok = out.every(o => o.ok);
  console.log(JSON.stringify({ moments: out, ok }, null, 1));
  process.exit(ok ? 0 : 1);
})();
