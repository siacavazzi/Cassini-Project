// A film made in the browser on the Mac's own page (main), timed: node film_main.cjs BASE FROM UNTIL OUT.json [SAVE.mp4]
// BASE is the page's address (http://host:port/ or .../after.html). The Export window is driven as a person would:
// the stretch marked, Export pressed, the film waited for.
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const fs = require("fs");
const [base, FROM, UNTIL, out, save] = process.argv.slice(2);
(async () => {
  const origin = new URL(base).origin;
  const br = await chromium.launch({ channel: "chrome", headless: true, args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`] });
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addInitScript(() => { try { localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: true })); localStorage.setItem("cassini-welcome", "1"); } catch (e) {} });
  const page = await ctx.newPage(); const errs = [], reqs = { n: 0, tables: 0, retried: 0 };
  page.on("pageerror", e => { errs.push(e.message); console.log("PAGEERROR", e.message); });
  page.on("response", r => { if (/\/frames\//.test(r.url())) { reqs.n++; if (/steady\.json/.test(r.url())) reqs.tables++; if (r.status() === 503) reqs.retried++; } });
  await page.goto(`${base}?t=${FROM}&play=0`, { waitUntil: "load", timeout: 120000 });
  await page.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
  await page.waitForTimeout(1500);
  const setup = await page.evaluate(async ([a, b]) => {
    const S = cassiniSettings, E = cassiniExport;
    S.set("export.size", 1024); S.set("export.sound", false); S.set("export.caption", true); S.set("export.boomerang", false); S.set("export.adaptive", true);
    E.state.cams = "N"; E.open(); E.mark(utcToEt(a), utcToEt(b)); E.state.cams = "N";
    for (let i = 0; i < 600 && document.getElementById("exgo").disabled; i++) await new Promise(r => setTimeout(r, 100));
    return { sum: document.getElementById("exsum").innerText, go: !document.getElementById("exgo").disabled, secure: isSecureContext, cs: window.cassiniColourSmooth ? cassiniColourSmooth.strength() : null };
  }, [FROM, UNTIL]);
  console.log("setup", JSON.stringify(setup));
  const t0 = Date.now();
  if (!process.env.PLAN) {
    await page.evaluate(() => document.getElementById("exgo").click());
    let last = "";
    for (;;) {
      await page.waitForTimeout(2000);
      const s = await page.evaluate(() => ({ made: cassiniExport.state.made || null, said: document.getElementById("exstate").textContent, job: cassiniExport.state.job ? { here: !!cassiniExport.state.job.here } : null }));
      if (s.said !== last && (Date.now() - t0) % 20000 < 2100) console.log(Math.round((Date.now() - t0) / 1000) + " s", s.said, JSON.stringify(s.job));
      last = s.said;
      if (s.made || /Failed/.test(s.said) || Date.now() - t0 > 3 * 3600e3) { var end = s; break; }
    }
    const res = { base, FROM, UNTIL, setup, wallS: (Date.now() - t0) / 1000, made: end.made, said: end.said, reqs, errors: errs };
    if (save && end.made) {
      const b64 = await page.evaluate(async () => { const buf = new Uint8Array(await (await fetch(document.getElementById("exvid").src)).arrayBuffer()); let s = ""; for (let i = 0; i < buf.length; i += 32768) s += String.fromCharCode.apply(null, buf.subarray(i, i + 32768)); return btoa(s); });
      fs.writeFileSync(save, Buffer.from(b64, "base64")); res.bytes = fs.statSync(save).size;
    }
    fs.writeFileSync(out, JSON.stringify(res, null, 1)); console.log(JSON.stringify({ wallS: res.wallS, made: res.made, said: res.said, reqs, errors: errs.length }));
  }
  await br.close();
})();
