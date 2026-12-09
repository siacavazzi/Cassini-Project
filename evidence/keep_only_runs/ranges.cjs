// Keep only on a long stretch: the recipe's length, the link made from it opened again, an old link (every name written out)
const { chromium } = require("playwright");
const [root, page0, FROM, UNTIL, out] = process.argv.slice(2);
const fs = require("fs");
(async () => {
  const origin = new URL(root).origin, res = { page: page0 || "index", checks: [] };
  const check = (ok, what, extra) => { res.checks.push({ ok: !!ok, what, ...(extra || {}) }); console.log(ok ? "ok  " : "FAIL", what, extra ? JSON.stringify(extra) : ""); };
  const br = await chromium.launch({ channel: "chrome", headless: true, args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`] });
  const ctx = await br.newContext({ viewport: { width: 1680, height: 1000 } });
  const boot = async url => {
    const page = await ctx.newPage();
    page.on("pageerror", e => { console.log("PAGEERROR", e.message); res.pageerror = e.message; });
    let resp = null;
    try { resp = await page.goto(url, { waitUntil: "load", timeout: 120000 }); } catch (e) { return [page, "no answer: " + String(e.message).split("\n")[0]]; }
    if (resp.status() !== 200) return [page, resp.status()];
    await page.waitForFunction(() => window.cassiniMovieEdit && typeof catalog !== "undefined" && catalog && document.getElementById("loading").hidden, null, { timeout: 120000 });
    return [page, resp.status()];
  };
  const loaded = async page => {
    await page.waitForFunction(() => { const L = cassiniMovieEdit.loading, s = cassiniMovieEdit.state; return L && L.plan && !s.loading && s.frames.length > 0; }, null, { timeout: 180000 });
    await page.evaluate(() => { const b = document.getElementById("mlnow"); if (document.getElementById("mecard").classList.contains("loading")) b.click(); });
    await page.waitForTimeout(1200);
    await page.evaluate(() => { const b = document.querySelector("#meprep button"); if (b) b.click(); });
    await page.waitForTimeout(500);
  };
  // the editor's film (the kept frames' names), its removed count and its recipe
  const S = page => page.evaluate(() => {
    const E = cassiniMovieEdit, s = E.state, cams = new URLSearchParams(E.recipe()).get("cams");
    const film = s.frames.filter(e => cams.includes(e.cam) && !s.drop.has(e.id) && (!s.targets || s.targets.has(e.target || "UNKNOWN")) && (!s.filters || s.filters.has(e.filters))).map(e => e.id);
    const r = E.recipe();
    return { frames: s.frames.length, drop: s.drop.size, runs: (s.dropRuns || []).length, film, recipe: r, words: (new URLSearchParams(r).get("drop") || "").split(",").filter(Boolean).length, sum: document.getElementById("mesum").textContent };
  });
  // the film's plan as Save movie… works it out with the editor's cut (the page's own planner), every picture listed
  const planned = page => page.evaluate(async () => {
    const q = Object.fromEntries(new URLSearchParams(cassiniMovieEdit.recipe()));
    const p = await cassiniPlanLocal.plan({ ...q, fps: "auto", size: "512", sound: "0", caption: "0", list: "1" });
    return p.error ? { error: p.error } : { ids: p.pictures.map(e => e.id) };
  });
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
  const key = async (page, k, o = {}) => page.evaluate(([k, o]) => window.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...o })), [k, o]);
  const click = (page, i, o = {}) => page.evaluate(([i, o]) => { const E = cassiniMovieEdit, st = document.getElementById("mestrip"); let b = st.querySelector(`.meth[data-i="${i}"]`); if (!b && E.reveal) { E.reveal(i); b = st.querySelector(`.meth[data-i="${i}"]`); } b.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, ...o })); }, [i, o]);

  // ---- Keep only 200 of a long stretch
  let [page] = await boot(`${root}${page0}?t=${FROM}&play=0&welcome=0`);
  await page.evaluate(([FROM, UNTIL]) => cassiniMovieEdit.open({ a: utcToEt(FROM), b: utcToEt(UNTIL) }), [FROM, UNTIL]);
  await loaded(page);
  const s0 = await S(page);
  const vis = await page.evaluate(() => { const E = cassiniMovieEdit, s = E.state; return E.visible ? E.visible() : s.frames.map((e, i) => i).filter(i => document.getElementById("mestrip").children[i] && !document.getElementById("mestrip").children[i].hidden); });
  const a = Math.floor(vis.length * 0.5);
  await click(page, vis[a]); await click(page, vis[a + 199], { shiftKey: true }); await key(page, "k"); await page.waitForTimeout(800);
  const s1 = await S(page);
  res.keepOnly = { frames: s1.frames, film: s1.film.length, removed: s1.drop, recipeChars: s1.recipe.length, words: s1.words, sum: s1.sum };
  check(s1.film.length === 200 && s1.drop === s0.film.length - 200, `Keep only 200 of ${s0.film.length.toLocaleString()}: ${s1.drop.toLocaleString()} removed, the recipe is ${s1.recipe.length.toLocaleString()} characters in ${s1.words} word(s)`);
  // a removed frame put back in the middle of a run (Show left-out frames, click it, Delete), and two more removed among the kept
  await page.evaluate(() => document.getElementById("meshowout").click()); await page.waitForTimeout(600);
  const visAll = await page.evaluate(() => { const E = cassiniMovieEdit; return E.visible ? E.visible() : null; });
  const back = (visAll || vis)[Math.floor(vis.length * 0.2)];
  await click(page, back); await key(page, "Delete"); await page.waitForTimeout(400);
  await click(page, vis[a + 50]); await key(page, "Delete"); await page.waitForTimeout(300);
  await click(page, vis[a + 120]); await key(page, "Delete"); await page.waitForTimeout(600);
  const s2 = await S(page);
  check(s2.film.length === 199 && s2.drop === s1.drop + 1, `one frame put back, two more removed: ${s2.film.length} in the film, recipe ${s2.recipe.length.toLocaleString()} characters in ${s2.words} words`, { drop: new URLSearchParams(s2.recipe).get("drop").slice(0, 400) });
  const p2 = await planned(page);
  check(p2.ids && same(p2.ids, s2.film), `the film's plan with that cut has the editor's ${s2.film.length} frames`, p2.error ? p2 : { planned: p2.ids.length });
  // undo back to nothing removed: the recipe has no drop
  for (let k = 0; k < 4; k++) { await key(page, "z", { metaKey: true }); await page.waitForTimeout(250); }
  const s3 = await S(page);
  check(s3.drop === 0 && !new URLSearchParams(s3.recipe).get("drop"), "four undos: nothing removed, no drop in the recipe");
  // ---- the link (Copy link's address) opened in a new page
  const link = `${root}${page0}?t=${FROM}&play=0&welcome=0&cut=${encodeURIComponent(s2.recipe)}`;
  res.link = { chars: link.length };
  await page.close();
  let status; [page, status] = await boot(link);
  res.link.status = status;
  if (status !== 200) check(false, `the link (${link.length.toLocaleString()} characters) does not open: the server answers ${status}`);
  else {
    await loaded(page);
    const s4 = await S(page);
    check(same(s4.film, s2.film) && s4.drop === s2.drop && s4.runs === 0, `the link (${link.length.toLocaleString()} characters) opens to the same ${s4.film.length} frames, ${s4.drop.toLocaleString()} removed`, { status, film: s4.film.length, drop: s4.drop, runs: s4.runs });
    check(s4.recipe === s2.recipe, "and its recipe is the one it was opened with");
  }
  await page.close();
  // ---- an old link: 600 removed frames each written out (as every link was before), 300 in a row and 300 every other one
  const N = s0.film, old = [...N.slice(1000, 1300), ...N.slice(2000, 2600).filter((x, i) => i % 2 === 0)];
  const oldRecipe = new URLSearchParams({ from: FROM, until: UNTIL, cams: new URLSearchParams(s0.recipe).get("cams"), drop: old.slice().sort().join(",") }).toString();
  [page, status] = await boot(`${root}${page0}?t=${FROM}&play=0&welcome=0&cut=${encodeURIComponent(oldRecipe)}`);
  await loaded(page);
  const s5 = await S(page), want5 = N.filter(x => !old.includes(x));
  check(same(s5.film, want5) && s5.drop === 600, `an old link naming 600 removed frames (${oldRecipe.length.toLocaleString()} characters) opens to the same film: ${s5.film.length.toLocaleString()} frames`, { drop: s5.drop });
  check(s5.recipe.length < oldRecipe.length, `and is written shorter from now on: ${s5.recipe.length.toLocaleString()} characters in ${s5.words} words`);
  // what this device keeps of the edit (localStorage: a recipe too long for it was dropped without a word)
  res.kept = await page.evaluate(() => Object.keys(localStorage).filter(k => /movie|edit|cut/i.test(k)).map(k => [k, localStorage.getItem(k).length]));
  const p5 = await planned(page);
  check(p5.ids && same(p5.ids, s5.film), "the film's plan with it has the same frames", p5.error ? p5 : { planned: p5.ids.length });
  res.ok = res.checks.every(c => c.ok) && !res.pageerror;
  if (out) fs.writeFileSync(out, JSON.stringify(res, null, 1));
  await br.close();
  process.exit(res.ok ? 0 : 1);
})();
