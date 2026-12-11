// Analyses rec.mjs recordings for the cost pass: what reaches Cloudflare (billed), by category, and the avoidable part.
//   node analyze.mjs [--wt WORKTREE] [--manifest manifest.json] [--json OUT] DIR...
// A request is "billed" when it went to the network (not the browser's memory or disk cache), to the site's host,
// on a Worker route: one Worker request each, plus one R2 Class B read unless the edge Cache API holds the object.
// Pages (static) requests are free and counted apart.
import fs from "node:fs";
import path from "node:path";

const argv = process.argv.slice(2);
const opt = {}; const dirs = [];
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) opt[argv[i].slice(2)] = argv[++i]; else dirs.push(argv[i]); }
const wt = opt.wt || path.join(process.env.HOME, "claude-scratch/cf-cost/wt");
const { loadKeys } = await import(path.join(wt, "web/public/keys.mjs"));
const K = await loadKeys();
const manifest = JSON.parse(fs.readFileSync(opt.manifest || path.join(process.env.HOME, "claude-scratch/cf-cost/manifest.json"), "utf8"));
const WORKER = /^\/(debug|export|flags|frames|prebuild|reel|stats)([/.]|$)|^\/(health|jumplog|usage|version\.json)$/;

function cat(route, status, r) {
  if (!route) return "other worker";
  if (["slices", "version", "depth", "health", "usage"].includes(route)) return "manifest/health";
  if (["steady_table", "fade_table", "pass_info", "tile_map", "mosaic_kind"].includes(route)) return "tables (" + route + ")";
  if (status === 404) return "404s (" + route + ")";
  if (["movie", "movie_plane", "mosaic_movie"].includes(route)) return "movie pictures";
  if (route === "mosaic") return "mosaic pictures";
  if (["processed", "frame"].includes(route)) return "single frames";
  if (route === "color") return "colour pictures";
  return route;
}

const all = [];
for (const d of dirs) for (const f of fs.readdirSync(d).filter(f => f.endsWith(".json") && !f.startsWith("summary"))) {
  const s = JSON.parse(fs.readFileSync(path.join(d, f), "utf8"));
  if (!s.requests) continue;
  const host = new URL(s.site).host;
  const rows = [];
  for (const r of s.requests) {
    let u; try { u = new URL(r.url); } catch (e) { continue; }
    if (!/^https?:$/.test(u.protocol)) continue;
    const onSite = u.host === host;
    const worker = onSite && WORKER.test(u.pathname);
    let a = null;
    if (worker) { try { a = K.canonical(r.method, u.pathname + u.search, manifest.families); } catch (e) { a = { route: null }; } }
    rows.push({ ...r, onSite, worker, path: u.pathname + u.search, route: a && a.route, key: a && (a.key || (a.alias_key ? a.alias_key + "#" + (a.frame || "") + "#" + (a.part_key || "") : null)), store: a && a.store,
      net: r.cache === "net" && !(r.canceled && !r.status) });
  }
  const minutes = s.seconds / 60;
  const w = rows.filter(r => r.worker);
  const billed = w.filter(r => r.net);
  const by = {};
  for (const r of billed) { const c = cat(r.route, r.status, r); (by[c] ||= { n: 0, bytes: 0 }); by[c].n++; by[c].bytes += r.bytes || 0; }
  // avoidable: the same URL to the network again; the same canonical object under another URL; the same 404 again
  const seenUrl = new Map(), seenKey = new Map();
  const av = { sameUrl: 0, sameUrlByRoute: {}, sameKeyOtherUrl: 0, sameKeyByRoute: {}, repeat404: 0, repeat404ByRoute: {}, cancelled: 0, cancelledByRoute: {}, cancelledBytes: 0 };
  for (const r of billed) {
    const n = seenUrl.get(r.path) || 0; seenUrl.set(r.path, n + 1);
    if (n) {
      if (r.status === 404) { av.repeat404++; av.repeat404ByRoute[r.route] = (av.repeat404ByRoute[r.route] || 0) + 1; }
      else { av.sameUrl++; av.sameUrlByRoute[r.route] = (av.sameUrlByRoute[r.route] || 0) + 1; }
    } else if (r.key && r.store === "r2") {
      const k = seenKey.get(r.key);
      if (k && k !== r.path) { av.sameKeyOtherUrl++; av.sameKeyByRoute[r.route] = (av.sameKeyByRoute[r.route] || 0) + 1; }
      else seenKey.set(r.key, r.path);
    }
  }
  // asked, then dropped by the page before the answer arrived (it still reached the Worker)
  for (const r of w.filter(r => r.cache === "net" && r.canceled)) { av.cancelled++; av.cancelledByRoute[r.route] = (av.cancelledByRoute[r.route] || 0) + 1; }
  const statics = rows.filter(r => r.onSite && !r.worker);
  const cached = w.filter(r => r.cache !== "net");
  const out = { dir: d, session: s.session, minutes: +minutes.toFixed(2), error: s.error,
    billed: billed.length, billed_per_min: +(billed.length / minutes).toFixed(1), billed_mb: +(billed.reduce((a, r) => a + (r.bytes || 0), 0) / 1e6).toFixed(1),
    browser_cache_hits: cached.length, pages_requests: statics.filter(r => r.cache === "net").length,
    by, avoidable: av,
    status404: billed.filter(r => r.status === 404).length, markers: billed.filter(r => r.marker).length };
  all.push(out);
}
for (const o of all) {
  console.log(`\n== ${o.dir.split("/").pop()}/${o.session}: ${o.minutes} min, ${o.billed} billed (${o.billed_per_min}/min, ${o.billed_mb} MB), ${o.browser_cache_hits} from browser cache, ${o.pages_requests} Pages${o.error ? "  ERROR" : ""}`);
  for (const [c, v] of Object.entries(o.by).sort((a, b) => b[1].n - a[1].n)) console.log(`   ${c.padEnd(28)} ${String(v.n).padStart(5)}  ${(v.n / o.minutes).toFixed(1).padStart(6)}/min  ${(v.bytes / 1e6).toFixed(1)} MB`);
  const a = o.avoidable;
  console.log(`   avoidable: same URL again ${a.sameUrl} ${JSON.stringify(a.sameUrlByRoute)}; same object other URL ${a.sameKeyOtherUrl} ${JSON.stringify(a.sameKeyByRoute)}; same 404 again ${a.repeat404} ${JSON.stringify(a.repeat404ByRoute)}; dropped in flight ${a.cancelled} ${JSON.stringify(a.cancelledByRoute)}`);
}
if (opt.json) fs.writeFileSync(opt.json, JSON.stringify(all, null, 1));
