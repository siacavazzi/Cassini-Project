// export_vs_timeline.cjs PAGE sample.json out.jsonl --only i,j: for each pass, the film the page plans for the pass
// (cassiniExport.planOf over the pass's span, cameras of the pass) against what the timeline window shows at the
// same pictures (movie mode, paused jumps); every plan picture's first address (publicUrl) fetched for its status.
const { chromium } = require("playwright-core"); const fs = require("fs");
const [pageF, sampleF, outF, , onlyS] = process.argv.slice(2); const PAGE = fs.readFileSync(pageF);
const S = JSON.parse(fs.readFileSync(sampleF)); const only = onlyS.split(",").map(Number);
const iso = et => new Date((et + 946727935.816) * 1000).toISOString().slice(0, 19);
(async () => {
  const br = await chromium.launch({ channel: "chrome", args: ["--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks"] });
  const out = fs.createWriteStream(outF);
  await Promise.all([0, 1, 2, 3].map(async w => {
    for (let q = w; q < only.length; q += 4) {
      const i = only[q], r = S[i];
      const ctx = await br.newContext({ viewport: { width: 1600, height: 1000 } }); const page = await ctx.newPage();
      await page.route(u => new URL(u).pathname === "/", rt => rt.request().resourceType() === "document" ? rt.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: PAGE }) : rt.continue());
      await page.addInitScript(() => { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 })); });
      const rec = { i, obs: r.obs, strat: r.strat, cam: r.cam };
      try {
        await page.goto(`http://192.168.68.51:8981/?t=${iso(r.et[0] - 30)}&view=follow&play=0&movie=1&welcome=0&tour=0`);
        await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 240000 });
        await page.waitForTimeout(5000);
        const plan = await page.evaluate(async ([a, b]) => {
          cassiniExport.mark(a, b); cassiniExport.state.cams = null;
          const key = cassiniExport.params(); const p = await cassiniExport.planOf(key);
          if (!p.ok) return { key, error: p.error };
          const pics = p.plan.pictures.map(x => ({ id: x.id, cam: x.cam, t: x.t, first: x.first, src: cassiniExport.publicUrl(x.src), tries: x.tries.map(t => [t[0], cassiniExport.publicUrl(t[1])]) }));
          for (const x of pics) { try { const rr = await fetch(x.src, { method: "GET" }); x.status = rr.status; } catch (e) { x.status = -1; } }
          return { key, count: p.plan.count, pics };
        }, [r.et[0] - 1, r.et[r.et.length - 1] + 1]);
        rec.plan = plan;
        rec.cmp = [];
        if (plan.pics) {
          const mine = plan.pics.filter(x => x.cam === r.cam);
          const step = Math.max(1, Math.floor(mine.length / 5));
          for (let k = 0; k < mine.length; k += step) {
            const x = mine[k], et = r.et[r.ids.indexOf(x.id)];
            if (et == null) continue;
            await page.evaluate(et => setTime(et + 1), et); await page.waitForTimeout(3500);
            const sh = await page.evaluate(cam => { const c = [...document.querySelectorAll(`[data-cam="${cam}"]`)].find(c => c.querySelector("img.shot")); const im = c.querySelector("img.shot"); return { src: im.dataset.src || im.getAttribute("src"), tag: (c.querySelector(".kindtag") || {}).textContent }; }, r.cam);
            rec.cmp.push({ id: x.id, film: x.src, first: x.first, timeline: sh.src, tag: sh.tag, href: await page.evaluate(() => cassiniLink.href()) });
          }
        }
        rec.timelineIds = r.ids.length;
      } catch (e) { rec.error = String(e).slice(0, 300); }
      out.write(JSON.stringify(rec) + "\n"); console.log(i, r.strat, r.obs, rec.error || (rec.plan && (rec.plan.error || rec.plan.count)));
      await ctx.close();
    }
  }));
  out.end(); await br.close();
})();
