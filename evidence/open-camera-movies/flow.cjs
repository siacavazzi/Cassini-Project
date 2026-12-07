// node flow.cjs PORT OUT LABEL
const { chromium } = require("playwright");
const fs = require("fs");
const THREE = "/tmp/three/package";
const [port, out, label] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 }, recordVideo: { dir: out, size: { width: 1440, height: 900 } } });
  const page = await ctx.newPage();
  page.on("pageerror", e => console.log("PAGEERROR", e.message));
  await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => { let body = fs.readFileSync(`${THREE}/${r.request().url().split("three@0.128.0/")[1]}`, "utf8"); if (r.request().url().endsWith("three.min.js")) body += "\n;THREE.WebGLRenderer.prototype.render = function () {};\n"; r.fulfill({ body, headers: { "Content-Type": "application/javascript" } }); });
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(() => { try { if (!sessionStorage.getItem("rig")) { localStorage.clear(); sessionStorage.setItem("rig", "1"); } localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); localStorage.setItem("cassini.tour.seen", "1"); localStorage.setItem("cassini-welcome", "1"); } catch (e) {} });
  let phase = "page"; const reqs = [];
  page.on("request", r => { const u = r.url(); if (/\/(frames|export|prebuild|reel)\b/.test(u)) reqs.push({ phase, u: u.replace(/^https?:\/\/[^/]+/, ""), m: r.method(), body: r.postData() }); });
  await page.goto(`http://127.0.0.1:${port}/?t=2005-07-07T03:00:00&view=saturn&play=0`);
  await page.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
  await page.waitForTimeout(2500);
  const caption = t => page.evaluate(t => { let c = document.getElementById("rigcap"); if (!c) { c = document.createElement("div"); c.id = "rigcap"; Object.assign(c.style, { position: "fixed", zIndex: 99999, left: "50%", top: "40px", transform: "translateX(-50%)", padding: "6px 14px", borderRadius: "6px", background: "rgba(0,0,0,.85)", color: "#fff", font: "600 16px system-ui", pointerEvents: "none", border: "1px solid rgba(255,255,255,.3)" }); document.body.appendChild(c); } c.textContent = t; c.hidden = !t; }, t);
  await page.evaluate(() => { const c = document.createElement("div"); c.id = "rigcur"; Object.assign(c.style, { position: "fixed", zIndex: 99999, width: "14px", height: "14px", borderRadius: "50%", border: "2px solid #fff", background: "rgba(255,80,80,.6)", pointerEvents: "none", transform: "translate(-50%,-50%)", left: "-20px", top: "-20px" }); document.body.appendChild(c); addEventListener("pointermove", e => { c.style.left = e.clientX + "px"; c.style.top = e.clientY + "px"; }, true); });
  const center = async sel => { const b = await (await page.$(sel)).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
  const click = async sel => { const [x, y] = await center(sel); await page.mouse.move(x, y, { steps: 12 }); await page.waitForTimeout(300); await page.mouse.click(x, y); };
  // 1. close the NAC window
  await caption(`${label}: close the Narrow-angle Camera window`);
  await click("#imgcard .titlebar .close"); await page.waitForTimeout(1200);
  console.log(label, "liveCams:", await page.evaluate(() => cassiniFeeds.liveCams()));
  // 2. the stretch
  await caption(`${label}: highlight 2005-07-07 00:00–12:00 (55 NAC + 33 WAC frames)`);
  const r = await page.evaluate(() => { const b = document.getElementById("tl").getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; });
  const xa = r.x + await page.evaluate(w => etToX(utcToEt("2005-07-07T00:00:00"), w), r.w), xb = r.x + await page.evaluate(w => etToX(utcToEt("2005-07-07T12:00:00"), w), r.w), y = r.y + r.h / 2;
  await page.mouse.move(xa, y, { steps: 8 }); await page.waitForTimeout(300);
  await page.mouse.down(); await page.mouse.move(xb, y, { steps: 25 }); await page.mouse.up();
  await page.waitForTimeout(1500);
  console.log(label, "after drag:", JSON.stringify(await page.evaluate(() => ({ a: cassiniExport.state.a, b: cassiniExport.state.b, bar: document.getElementById("segbar").hidden, r: document.getElementById("tl").getBoundingClientRect().toJSON() }))), xa, xb, y);
  await page.screenshot({ path: `${out}/drag.png` });
  // 3. Edit
  phase = "editor";
  await caption(`${label}: Edit (make a movie of the stretch)`);
  await click("#segedit");
  for (let i = 0; i < 40; i++) { await page.waitForTimeout(500); if (!(await page.evaluate(() => document.getElementById("mecard").classList.contains("loading")))) break; }
  if (await page.evaluate(() => document.getElementById("mecard").classList.contains("loading"))) { await caption(`${label}: Open now`); await click("#mlnow"); }
  await page.waitForTimeout(4000);
  const st = () => page.evaluate(() => ({ cams: cassiniExport.state.cams, strip: [...document.querySelectorAll("#mestrip .meth:not([hidden]) b")].map(b => b.textContent[0]).join(""), tabs: document.getElementById("metabs").hidden ? "" : document.getElementById("metabs").innerText.replace(/\s+/g, " "), note: document.getElementById("mecamnote").innerText, sum: document.getElementById("mesum").innerText }));
  const s1 = await st(); console.log(label, "editor:", JSON.stringify(s1));
  await caption(`${label}: the editor shows ${s1.cams === "N" ? "NAC" : s1.cams === "W" ? "WAC" : s1.cams} frames`);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${out}/editor.png` });
  const has = await page.$("#mealso");
  if (has) {
    phase = "also";
    await caption(`${label}: Load NAC too`);
    await click("#mealso");
    await page.waitForTimeout(4000);
    const s2 = await st(); console.log(label, "after load too:", JSON.stringify(s2));
    await caption(`${label}: both cameras loaded; NAC/WAC tabs over the strip`);
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${out}/load_too.png` });
  }
  await caption("");
  await ctx.close(); await br.close();
  const camOf = u => { const m = u.match(/\/(?:frames|reel)\/(?:[a-z]+\/)?([NW])\d{9,}/); return m ? m[1] : null; };
  console.log(label, "all plan requests:", JSON.stringify(reqs.filter(x => /plan\.json/.test(x.u)).map(x => [x.phase, new URL("http://x" + x.u).searchParams.get("cams")])));
  for (const p of ["editor", "also"]) {
    const rs = reqs.filter(x => x.phase === p); if (!rs.length) continue;
    const n = { N: 0, W: 0 }; rs.forEach(x => { const c = camOf(x.u); if (c) n[c]++; });
    const plans = rs.filter(x => /plan\.json/.test(x.u)).map(x => new URL("http://x" + x.u).searchParams.get("cams"));
    const pre = rs.filter(x => /\/prebuild$/.test(x.u.split("?")[0])).map(x => (x.body || x.u).match(/cams=([NW]+)/)?.[1]);
    console.log(label, p, "requests:", rs.length, "picture requests NAC:", n.N, "WAC:", n.W, "plan cams:", JSON.stringify(plans), "make-ahead cams:", JSON.stringify(pre));
  }
  fs.writeFileSync(`${out}/requests.json`, JSON.stringify(reqs, null, 1));
})();
