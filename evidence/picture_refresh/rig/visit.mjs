// Rig: one visit in a browser with a kept profile (its disk cache survives between visits, as a returning visitor's
// does). Records, for each picture, whether Chrome took it from its own cache or asked the network.
//   node visit.mjs URL PROFILE_DIR OUT.png OUT.json "caption"
import fs from "node:fs";
import { chromium } from "playwright";
const [, , url, profile, png, out, caption] = process.argv;
const ctx = await chromium.launchPersistentContext(profile, { viewport: { width: 1140, height: 420 }, deviceScaleFactor: 2 });
const page = ctx.pages()[0] || await ctx.newPage();
const cdp = await ctx.newCDPSession(page);
await cdp.send("Network.enable");
const reqs = new Map();
cdp.on("Network.requestWillBeSent", e => reqs.set(e.requestId, { url: e.request.url, from: "network" }));
cdp.on("Network.requestServedFromCache", e => { const r = reqs.get(e.requestId); if (r) r.from = "browser cache"; });
cdp.on("Network.responseReceived", e => { const r = reqs.get(e.requestId); if (r) { r.status = e.response.status; if (e.response.fromDiskCache || e.response.fromMemoryCache) r.from = "browser cache"; } });
await page.goto(url);
await page.waitForFunction(() => window.ready === true, null, { timeout: 20000 });
await page.waitForTimeout(300);
const pics = [...reqs.values()].filter(r => /\.webp/.test(r.url));
const slices = [...reqs.values()].find(r => /slices\.json/.test(r.url));
const revisions = await page.evaluate(() => window.revisions ?? null);
await page.evaluate(([pics, caption, revisions]) => {
  document.getElementById("sub").textContent = caption + "   ·   revisions in slices.json: " + JSON.stringify(revisions ?? null);
  for (const d of document.querySelectorAll(".c div")) {
    const r = pics.find(p => p.url === d.dataset.url);
    const b = document.createElement("b");
    b.textContent = r ? (r.from === "browser cache" ? "from the browser's cache (no request)" : "fetched over the network") : "?";
    b.style.color = r && r.from === "browser cache" ? "#7d7" : "#fc6";
    d.prepend(b);
  }
}, [pics, caption, revisions]);
await page.screenshot({ path: png });
fs.writeFileSync(out, JSON.stringify({ url, caption, revisions, slices, pictures: pics }, null, 1));
for (const p of pics) console.log(`  ${p.from.padEnd(14)} ${p.status ?? ""} ${p.url.replace(/^https?:\/\/[^/]+/, "")}`);
await ctx.close();
