// Local stand-in for staging's one host: the Worker's route prefixes go to the local Worker (wrangler dev), everything
// else is the static site served as Pages serves it (Cache-Control: public, max-age=0, must-revalidate, with an ETag,
// so the browser revalidates). Every request that reaches this server is logged: these are what Cloudflare would bill.
//   node serve.mjs SITE_DIR PORT WORKER_URL LOG
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const [dir, port, worker, logFile] = process.argv.slice(2);
const WORKER = ["/debug", "/export", "/flags", "/frames", "/prebuild", "/reel", "/stats"];
const EXACT = new Set(["/health", "/jumplog", "/usage", "/version.json"]);
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".webp": "image/webp",
  ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".bin": "application/octet-stream", ".css": "text/css", ".glb": "model/gltf-binary",
  ".woff2": "font/woff2", ".txt": "text/plain", ".ico": "image/x-icon", ".mp3": "audio/mpeg", ".gz": "application/gzip" };
const log = fs.createWriteStream(logFile, { flags: "a" });
const etags = new Map();
const isWorker = p => EXACT.has(p) || WORKER.some(w => p === w || p.startsWith(w + "/") || p.startsWith(w + "."));

http.createServer((req, res) => {
  const u = new URL(req.url, "http://x");
  const t = Date.now();
  const done = (status, bytes, kind) => log.write(JSON.stringify({ t, m: req.method, u: req.url, s: status, b: bytes, k: kind, ms: Date.now() - t }) + "\n");
  if (isWorker(u.pathname)) {
    const up = http.request(worker + req.url, { method: req.method, headers: { ...req.headers, host: new URL(worker).host } }, r => {
      res.writeHead(r.statusCode, r.headers);
      let n = 0; r.on("data", c => { n += c.length; res.write(c); }); r.on("end", () => { res.end(); done(r.statusCode, n, "worker"); });
    });
    up.on("error", () => { res.writeHead(502); res.end(); done(502, 0, "worker"); });
    res.on("close", () => { if (!res.writableEnded) { up.destroy(); done(499, 0, "worker"); } });
    req.pipe(up);
    return;
  }
  let p = path.join(dir, decodeURIComponent(u.pathname));
  if (!p.startsWith(dir)) { res.writeHead(403); res.end(); return done(403, 0, "pages"); }
  try { if (fs.statSync(p).isDirectory()) p = path.join(p, "index.html"); } catch (e) {}
  fs.stat(p, (err, st) => {
    if (err) { res.writeHead(404); res.end(); return done(404, 0, "pages"); }
    let tag = etags.get(p);
    if (!tag) { tag = '"' + crypto.createHash("md5").update(p + st.size + st.mtimeMs).digest("hex") + '"'; etags.set(p, tag); }
    const h = { "Content-Type": TYPES[path.extname(p)] || "application/octet-stream", "Cache-Control": "public, max-age=0, must-revalidate", "ETag": tag };
    if (req.headers["if-none-match"] === tag) { res.writeHead(304, h); res.end(); return done(304, 0, "pages"); }
    res.writeHead(200, { ...h, "Content-Length": st.size });
    fs.createReadStream(p).pipe(res).on("finish", () => done(200, st.size, "pages"));
  });
}).listen(+port, "127.0.0.1");
