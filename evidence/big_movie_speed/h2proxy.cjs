// a stand-in for the hosted site's network: HTTP/2 (many requests at once, as Cloudflare serves) with a fixed wait
// before every answer (a fresh picture from Cloudflare takes 150 to 400 ms). node h2proxy.cjs PORT UPSTREAM DELAY_MS
const http2 = require("http2"), http = require("http"), fs = require("fs");
const [port, up, delay] = [+process.argv[2], new URL(process.argv[3]), +process.argv[4] || 0];
const agent = new http.Agent({ keepAlive: true, maxSockets: 64 });
let n = 0, open = 0, most = 0;
const srv = http2.createSecureServer({ key: fs.readFileSync(__dirname + "/h2key.pem"), cert: fs.readFileSync(__dirname + "/h2cert.pem"), allowHTTP1: true });
srv.on("request", (req, res) => {
  n++; open++; most = Math.max(most, open);
  const h = {}; for (const k in req.headers) if (!k.startsWith(":") && k !== "connection" && k !== "host") h[k] = req.headers[k];
  const t0 = Date.now();
  const q = http.request({ host: up.hostname, port: up.port, path: req.url, method: req.method, headers: h, agent }, r => {
    const out = {}; for (const k in r.headers) if (!/^(connection|keep-alive|transfer-encoding)$/.test(k)) out[k] = r.headers[k];
    const chunks = []; r.on("data", c => chunks.push(c)); r.on("end", () => setTimeout(() => { try { res.writeHead(r.statusCode, out); res.end(Buffer.concat(chunks)); } catch (e) {} open--; }, Math.max(0, delay - (Date.now() - t0))));
  });
  q.on("error", () => { try { res.writeHead(502); res.end(); } catch (e) {} open--; });
  req.pipe(q);
});
srv.listen(port, "127.0.0.1", () => console.log("h2proxy", port, up.href, delay));
setInterval(() => console.log(new Date().toISOString().slice(11, 19), "requests", n, "most at once", most), 30000);
