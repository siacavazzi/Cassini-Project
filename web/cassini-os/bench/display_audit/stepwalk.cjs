// stepwalk.cjs PAGE step.json out.jsonl: the paused clock stepped onto each frame of each stretch (1 s after it),
// what the stretch camera's window shows there (picture address, tag, caption, visible)
const { chromium } = require("playwright-core"); const fs = require("fs");
const [pageF, stepF, outF] = process.argv.slice(2); const PAGE = fs.readFileSync(pageF); const E = JSON.parse(fs.readFileSync(stepF));
const iso = et => new Date((et + 946727935.816) * 1000).toISOString().slice(0, 19);
(async () => {
  const br = await chromium.launch({ channel: "chrome", args: ["--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks"] });
  const out = fs.createWriteStream(outF);
  let q = 0;
  await Promise.all([0, 1, 2].map(async () => { while (q < E.length) { const e = E[q++];
    const ctx = await br.newContext({ viewport: { width: 1600, height: 1000 } }); const page = await ctx.newPage();
    await page.route(u => new URL(u).pathname === "/", rt => rt.request().resourceType() === "document" ? rt.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: PAGE }) : rt.continue());
    await page.addInitScript(() => { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 })); });
    const rec = { name: e.name, kind: e.kind, cam: e.cam, steps: [] };
    try {
      await page.goto(`http://192.168.68.51:8981/?t=${iso(e.et[0] - 30)}&view=follow&play=0&welcome=0&tour=0${e.kind === "movie" ? "&movie=1" : ""}`);
      await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 240000 });
      await page.waitForTimeout(6000);
      for (let j = 0; j < e.ids.length; j++) {
        await page.evaluate(et => setTime(et + 1), e.et[j]); await page.waitForTimeout(1800);
        rec.steps.push({ id: e.ids[j], ...(await page.evaluate(cam => { const c = [...document.querySelectorAll(`[data-cam="${cam}"]`)].find(c => c.querySelector("img.shot")); const im = c.querySelector("img.shot"), well = c.querySelector(".well");
          return { src: im.dataset.src || im.getAttribute("src"), tag: (c.querySelector(".kindtag") || {}).textContent, vis: well.classList.contains("has-frame"), href: cassiniLink.href() }; }, e.cam)) });
      }
    } catch (err) { rec.error = String(err).slice(0, 200); }
    out.write(JSON.stringify(rec) + "\n"); console.log(e.name, rec.error || rec.steps.length); await ctx.close(); } }));
  out.end(); await br.close();
})();
