// export_final.cjs PAGE sample.json out.jsonl i,j,...: the film the page plans for each pass (cassiniExport.planOf
// over the pass's span) and, for every picture, each try fetched in order until one answers: the final address,
// its status chain and an FNV-style hash and length of the bytes (crypto.subtle needs a secure context) the film would get.
const { chromium } = require("playwright-core"); const fs = require("fs");
const [pageF, sampleF, outF, onlyS] = process.argv.slice(2); const PAGE = fs.readFileSync(pageF);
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
        rec.plan = await page.evaluate(async ([a, b]) => {
          cassiniExport.mark(a, b); cassiniExport.state.cams = null;
          const key = cassiniExport.params(); const p = await cassiniExport.planOf(key);
          if (!p.ok) return { key, error: p.error };
          const hex = buf => [...new Uint8Array(buf)].map(x => x.toString(16).padStart(2, "0")).join("").slice(0, 16);
          const pics = [];
          for (const x of p.plan.pictures) {
            const tries = x.tries.map(t => [t[0], cassiniExport.publicUrl(t[1])]), chain = [];
            let fin = null, sha = null;
            for (const [k, u] of tries) {
              let st = -1;
              try { const rr = await fetch(u); st = rr.status; if (rr.ok) { const by = new Uint8Array(await rr.arrayBuffer()); let h1 = 0x811c9dc5, h2 = 0x01000193 ^ by.length; for (let q = 0; q < by.length; q++) { h1 = Math.imul(h1 ^ by[q], 16777619); h2 = Math.imul(h2 ^ by[q], 2246822519); } sha = (h1 >>> 0).toString(16) + (h2 >>> 0).toString(16) + ":" + by.length; fin = [k, u]; } } catch (e) {}
              chain.push(st);
              if (fin) break;
            }
            pics.push({ id: x.id, cam: x.cam, t: x.t, first: x.first, tries: tries.map(t => t[0]), chain, fin, sha });
          }
          return { key, count: p.plan.count, pics };
        }, [r.et[0] - 1, r.et[r.et.length - 1] + 1]);
      } catch (e) { rec.error = String(e).slice(0, 300); }
      out.write(JSON.stringify(rec) + "\n"); console.log(i, r.strat, r.obs, rec.error || (rec.plan && (rec.plan.error || rec.plan.count)));
      await ctx.close();
    }
  }));
  out.end(); await br.close();
})();
