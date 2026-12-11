// The Movie Editor, driven in a browser, never shows one picture twice in a row and always finds a stretch's frames
// (Sam 12-10):
//  1. Stepping through a mosaic movie (Jupiter's 2000 approach movie, C23RI RMOV001; the north polar hexagon,
//     175SA NPOLMAP001) shows a new picture at every step: no step's picture is the same as the step before (the
//     stage compared pixel for pixel; before the fix 26 of 30 Jupiter steps and 24 of 30 hexagon steps were).
//  2. With both camera windows open, a stretch with one camera's frames only lists and keeps them all, whatever
//     camera the stretch before was (a NAC stretch then a WAC-only one showed "0 of 20 frames in the movie"), both ways.
// Run: node web/test_movie_editor_steps_page.cjs http://127.0.0.1:PORT OUT
// (a frame server or a public site with the cache's pictures and replay data; screenshots go to OUT)
const { chromium } = require("playwright");
const fs = require("fs");
const [base, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const check = (ok, what) => { console.log(ok ? "ok" : "FAIL", what); if (!ok) process.exitCode = 1; };
const MOVIES = [["jupiter", "2000-12-11T18:30:00Z", "2000-12-11T21:30:00Z", "N", 24],
                ["hexagon", "2012-11-27T23:00:00Z", "2012-11-28T03:00:00Z", "W", 20]];
// [first stretch (sets the movie's camera), then a stretch with only the other camera's frames]
const ONE_CAMERA = [["from=2000-12-11T18:30:00Z&until=2000-12-11T19:30:00Z&cams=N", "from=2006-03-21T17:00:00Z&until=2006-03-21T18:00:00Z", "W"],
                    ["from=2006-03-21T17:00:00Z&until=2006-03-21T18:00:00Z&cams=W", "from=2000-12-11T19:30:00Z&until=2000-12-11T20:30:00Z", "N"]];
(async () => {
  const br = await chromium.launch();
  const ctx = await br.newContext({ viewport: { width: 1400, height: 950 } });
  await ctx.addInitScript(() => { try {
    localStorage.setItem("cassini-welcome", "1");
    localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false }));
    localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: true }));
  } catch (e) {} });
  const page = await ctx.newPage();
  page.on("pageerror", e => console.log("PAGEERROR", e.message));
  await page.goto(`${base}/?t=2000-12-11T19:05:23&view=follow&play=0`);
  await page.waitForFunction("window.cassiniMovieEdit && document.getElementById('loading') && document.getElementById('loading').hidden", null, { timeout: 240000 });
  await page.waitForTimeout(3000);
  const open = async r => {
    await page.evaluate(r => cassiniMovieEdit.open(r), r);
    await page.waitForFunction(() => !cassiniMovieEdit.state.loading && !document.getElementById("mecard").classList.contains("loading"), null, { timeout: 600000 });
    await page.waitForTimeout(2500);
  };
  const state = () => page.evaluate(() => { const s = cassiniMovieEdit.state; return { listed: s.frames.length, cams: [...new Set(s.frames.map(e => e.cam))].join(""),
    sum: document.getElementById("mesum").textContent, sel: s.frames[s.sel] && s.frames[s.sel].id }; });

  // 1. stepping a mosaic movie: a new picture at every step
  for (const [name, a, b, cam, steps] of MOVIES) {
    await open(`from=${a}&until=${b}&cams=${cam}`);
    const s0 = await state();
    console.log(name, JSON.stringify(s0));
    const card = await page.$("#mecard"), box = await card.boundingBox();
    // the stage's picture (the planet's square above the controls; the tag line over it left out)
    const clip = { x: box.x + 250, y: box.y + 48, width: 310, height: 312 };
    let prev = null, same = 0, shown = 0, lastId = null;
    for (let i = 0; i < steps; i++) {
      const id = (await state()).sel;
      if (id === lastId) break;   // the list's end
      lastId = id; shown++;
      await page.waitForTimeout(1800);
      const buf = await page.screenshot({ clip, path: `${out}/${name}_${String(i).padStart(3, "0")}_${id}.png` });
      if (prev && Buffer.compare(prev, buf) === 0) { same++; console.log(`  step ${i} ${id}: the same picture as the step before`); }
      prev = buf;
      await page.keyboard.press("ArrowRight");
    }
    check(shown >= 10, `${name}: ${shown} steps looked at`);
    check(same === 0, `${name}: ${same} of ${shown} steps show the same picture as the step before`);
  }

  // 2. one camera's frames only, after a stretch of the other camera, both windows open
  for (const [first, second, cam] of ONE_CAMERA) {
    await open(first);
    await open(second);
    const s = await state();
    await page.screenshot({ path: `${out}/one_camera_${cam}.png` });
    const m = /^([\d,]+) of ([\d,]+) /.exec(s.sum) || [];
    check(s.listed > 0 && s.cams === cam && m[1] && m[1] === m[2], `${cam} only after the other camera: ${s.listed} listed, "${s.sum}"`);
  }
  await ctx.close(); await br.close();
})().catch(e => { console.error(e); process.exit(1); });
