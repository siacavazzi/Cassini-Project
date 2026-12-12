const { chromium } = require("playwright");
const fs = require("fs");
const [page_, out] = process.argv.slice(2);
const FR = JSON.parse(fs.readFileSync("/tmp/me7/frames.json"));
(async () => {
  const br = await chromium.launch();
  const ctx = await br.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  await ctx.addInitScript(() => { try {
    localStorage.setItem("cassini-welcome", "1");
    localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false }));
    localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: true }));
  } catch (e) {} });
  await ctx.route(/\/export\/plan\.json/, r => {
    const u = r.request().url(), whole = /mos=whole/.test(u);
    const p = whole ? [] : FR;
    r.fulfill({ contentType: "application/json", body: JSON.stringify({ pictures: p, count: p.length, seconds: 5, frames: p.length, rate: 12, width: 512, height: 512 }) });
  });
  await ctx.route(/cdn\.jsdelivr\.net\/npm\/([^@]+)@[^/]+\/(.*)/, r => {
    const m = r.request().url().match(/npm\/([^@]+)@[^/]+\/(.*)$/);
    const f = `/tmp/npmx/node_modules/${m[1]}/${m[2]}`;
    r.fulfill({ status: 200, contentType: f.endsWith("js") ? "application/javascript" : "text/plain", body: fs.readFileSync(f) });
  });
  await ctx.route(/fonts\.(googleapis|gstatic)/, r => r.fulfill({ status: 200, contentType: "text/css", body: "" }));
  await ctx.route(/localhost:8765|\/frames\//, r => r.fulfill({ status: 404, body: "" }));
  const page = await ctx.newPage();
  page.on("pageerror", e => console.log("PAGEERROR", e.message));
  await page.goto(`http://127.0.0.1:8811/${page_}?t=2008-02-25T13:34:05&view=saturn&speed=600&play=0&welcome=0`);
  await page.waitForFunction("window.cassiniMovieEdit", null, { timeout: 120000 });
  await page.waitForFunction("typeof catalog !== 'undefined' || window.cassiniCatalogReady", null, { timeout: 120000 }).catch(()=>{}); await page.waitForTimeout(8000);
  await page.evaluate(() => cassiniMovieEdit.open("from=2008-02-25T12:00:00Z&until=2008-02-25T16:00:00Z&cams=W"));
  await page.waitForFunction(() => !cassiniMovieEdit.state.loading && !document.getElementById("mecard").classList.contains("loading"), null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  const card = await page.$("#mecard");
  await card.screenshot({ path: `${out}_1.png` });
  await page.click('#memos button[data-v="whole"]');
  await page.waitForFunction(() => !cassiniMovieEdit.state.loading, null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  const st = await page.evaluate(() => ({ side: !document.querySelector("#mecard .meside").hidden, empty: document.getElementById("meempty").textContent, frames: cassiniMovieEdit.state.frames.length }));
  console.log(JSON.stringify(st));
  await card.screenshot({ path: `${out}_2.png` });
  if (st.side) {
    await page.click('#memos button[data-v=""]');
    await page.waitForFunction(() => !cassiniMovieEdit.state.loading, null, { timeout: 60000 });
    await page.waitForTimeout(1500);
    console.log("back:", await page.evaluate(() => cassiniMovieEdit.state.frames.length));
    await card.screenshot({ path: `${out}_3.png` });
  }
  await br.close();
})();
