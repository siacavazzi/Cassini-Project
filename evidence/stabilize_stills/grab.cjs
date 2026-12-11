// open the Movie Editor on a recipe and save the stage picture of each film frame: node grab.cjs BASE TIME RECIPE OUT
const { chromium } = require("playwright");
const fs = require("fs");
const [base, t, recipe, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const pg = await br.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  pg.on("pageerror", e => console.log("PAGEERROR", e.message));
  await pg.goto(`${base}/?t=${t}&welcome=0&tour=0&play=0`, { waitUntil: "load", timeout: 120000 });
  await pg.waitForFunction(() => !!window.cassiniMovieEdit, null, { timeout: 120000 });
  await pg.waitForTimeout(4000);
  await pg.evaluate(r => window.cassiniMovieEdit.open(r), recipe);
  await pg.waitForFunction(() => { const s = cassiniMovieEdit.state; return s && !s.loading && s.frames.length > 0; }, null, { timeout: 300000 });
  // (the export's stretch marked to the editor's, as Edit frames… opens it: the film and the pictures made here follow the editor's choices)
  await pg.evaluate(() => { const s = cassiniMovieEdit.state; window.cassiniExport.mark(s.a, s.b); });
  await pg.waitForTimeout(3000);
  console.log("cut", await pg.evaluate(() => window.cassiniMovieCut()));
  // (open now, without waiting for every picture to be made ahead)
  for (let k = 0; k < 600 && await pg.evaluate(() => !!document.querySelector(".loading #mlnow, #mlnow")) && await pg.evaluate(() => { const b = document.getElementById("mlnow"); return b && b.offsetParent && !b.disabled; }); k++) { await pg.keyboard.press("Enter"); await pg.waitForTimeout(500); if (await pg.evaluate(() => !document.querySelector(".loading"))) break; }
  await pg.waitForFunction(() => { const el = document.getElementById("mestznote"); return !el || el.hidden || !/Steadying/.test(el.textContent); }, null, { timeout: 300000 }).catch(() => {});
  await pg.waitForTimeout(3000);
  const n = await pg.evaluate(() => cassiniMovieEdit.state.frames.length);
  const note = await pg.evaluate(() => { const el = document.getElementById("mestznote"); return el ? el.textContent : ""; });
  console.log("frames", n, "|", note);
  const ids = [];
  for (let i = 0; i < n; i++) {
    if (i) await pg.keyboard.press("ArrowRight");
    await pg.waitForTimeout(1800);
    const id = await pg.evaluate(() => { const s = cassiniMovieEdit.state; return s.frames[s.sel] ? s.frames[s.sel].id : "none"; });
    const url = await pg.evaluate(() => document.getElementById("mecanvas").toDataURL("image/png"));
    fs.writeFileSync(`${out}/${String(i).padStart(3, "0")}_${id}.png`, Buffer.from(url.split(",")[1], "base64"));
    ids.push(id);
  }
  fs.writeFileSync(`${out}/note.txt`, note + "\n");
  await br.close();
})();
