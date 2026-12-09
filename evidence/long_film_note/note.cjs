// the Export window's plan line for three stretches, on the page before and after (the long-film note and the size)
const { chromium } = require("playwright");
const fs = require("fs");
const [root, out, ...pages] = process.argv.slice(2);
const STRETCH = [["1373", "2017-04-01T00:00:00", "2017-05-01T00:00:00", "N"], ["12998", "2017-01-01T00:00:00", "2017-09-16T00:00:00", "N"], ["24830", "2005-01-01T00:00:00", "2006-01-01T00:00:00", "NW"]];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const origin = new URL(root).origin, res = {};
  const br = await chromium.launch({ channel: "chrome", headless: true, args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`] });
  for (const pg of pages) {
    const tag = pg.replace(".html", "") || "index";
    const ctx = await br.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    page.on("pageerror", e => console.log(tag, "PAGEERROR", e.message));
    await page.goto(`${root}${pg}?t=2017-04-01T00:00:00&play=0&welcome=0`, { waitUntil: "load", timeout: 120000 });
    await page.waitForFunction(() => window.cassiniExport && typeof catalog !== "undefined" && catalog && document.getElementById("loading").hidden, null, { timeout: 120000 });
    await page.waitForTimeout(1500);
    for (const [name, FROM, UNTIL, CAMS] of STRETCH) {
      await page.evaluate(({ FROM, UNTIL, CAMS }) => {
        const S = cassiniSettings, EX = cassiniExport;
        S.set("export.size", 1024); S.set("export.sound", true); S.set("export.caption", true); S.set("export.boomerang", false); S.set("export.adaptive", true);
        EX.state.cams = CAMS; EX.mark(utcToEt(FROM), utcToEt(UNTIL), "new"); EX.state.cams = CAMS; EX.open();
      }, { FROM, UNTIL, CAMS });
      await page.waitForFunction(() => /pictures \(NAC/.test(document.getElementById("exsum").textContent), null, { timeout: 120000 });
      await page.waitForTimeout(1200);
      const text = await page.evaluate(() => document.getElementById("exsum").innerText);
      (res[tag] = res[tag] || {})[name] = text; console.log(tag, name, "|", text.replace(/\n/g, " / "));
      await page.locator("#excard").screenshot({ path: `${out}/${tag}-${name}.png` });
    }
    if (process.env.FAIL) {
      // a film the browser refuses the memory for (stood in: the film's Blob throws what Chrome throws): what the window says
      const said = await page.evaluate(async () => {
        const B = window.Blob;
        window.Blob = function (parts, o) { if (o && o.type === "video/mp4") throw new RangeError("Array buffer allocation failed"); return new B(parts, o); };
        window.Blob.prototype = B.prototype;
        const EX = cassiniExport; EX.state.cams = "N"; EX.mark(utcToEt("2017-04-20T00:00:00"), utcToEt("2017-04-21T00:00:00"), "new"); EX.state.cams = "N";
        let last = "", r = null, threw = null;
        try { r = await EX.makeFilm(EX.params(), { tell: t => { last = t; } }); } catch (e) { threw = String(e); }
        window.Blob = B;
        return { error: r && r.error, last, threw };
      });
      res[tag].refused = said; console.log(tag, "refused |", JSON.stringify(said));
    }
    await ctx.close();
  }
  fs.writeFileSync(`${out}/notes.json`, JSON.stringify(res, null, 1));
  await br.close();
})();
