// the editor on the page before and after: the same steps, a screenshot of the card after each, compared
const { chromium } = require("playwright");
const fs = require("fs"), cp = require("child_process");
const [root, FROM, UNTIL, out] = process.argv.slice(2);
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const origin = new URL(root).origin;
  const br = await chromium.launch({ channel: "chrome", headless: true, args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`] });
  const shots = {};
  for (const [tag, path] of [["old", "old.html"], ["new", ""]]) {
    const ctx = await br.newContext({ viewport: { width: 1680, height: 1000 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", e => console.log(tag, "PAGEERROR", e.message));
    await page.goto(`${root}${path}?t=${FROM}&play=0&welcome=0`, { waitUntil: "load" });
    await page.waitForFunction(() => window.cassiniMovieEdit && typeof catalog !== "undefined" && catalog && document.getElementById("loading").hidden, null, { timeout: 120000 });
    await page.waitForTimeout(1500);
    await page.evaluate(([FROM, UNTIL]) => cassiniMovieEdit.open({ a: utcToEt(FROM), b: utcToEt(UNTIL) }), [FROM, UNTIL]);
    await page.waitForFunction(() => { const L = cassiniMovieEdit.loading; return L && L.plan && !cassiniMovieEdit.state.loading; }, null, { timeout: 120000 });
    await page.evaluate(() => { const b = document.getElementById("mlnow"); if (document.getElementById("mecard").classList.contains("loading")) b.click(); });
    await page.waitForTimeout(1500);
    // (Pre-process stopped, so the two pages ask the server for the same things)
    await page.evaluate(() => { const b = document.querySelector("#meprep button"); if (b) b.click(); });
    // (and a frame's made-here picture not used for its thumbnail: how many were made by now differs from run to run)
    await page.evaluate(() => { if (window.cassiniPicturesHere) window.cassiniPicturesHere.kept = () => null; });
    const settle = async () => {
      // every picture of the strip in view loaded or failed, and the stage drawn
      await page.waitForTimeout(700);
      for (let k = 0; k < 60; k++) {
        const busy = await page.evaluate(() => { const s = document.getElementById("mestrip").getBoundingClientRect(); return [...document.querySelectorAll("#mestrip .meth:not([hidden]) img")].filter(i => { const r = i.getBoundingClientRect(); return r.bottom > s.top && r.top < s.bottom && !i.complete; }).length; });
        if (!busy) break; await page.waitForTimeout(500);
      }
      await page.waitForTimeout(900);
    };
    const S = () => page.evaluate(() => { const s = cassiniMovieEdit.state, st = document.getElementById("mestrip"); return { sel: s.sel, picked: s.picked.size, drop: s.drop.size, top: Math.round(st.scrollTop), h: st.scrollHeight, pos: document.getElementById("mepos").textContent, sum: document.getElementById("mesum").textContent, buttons: st.querySelectorAll(".meth").length, shown: st.querySelectorAll(".meth:not([hidden])").length }; });
    const key = (k, o) => page.keyboard.press(o ? `${o}+${k}` : k);
    const clickNth = async (n, mod) => { const b = page.locator("#mestrip .meth:not([hidden])").nth(n); await b.click({ modifiers: mod || [] }); };
    const steps = [
      ["open", async () => {}],
      ["right x13", async () => { for (let k = 0; k < 13; k++) { await key("ArrowRight"); await page.waitForTimeout(60); } }],
      ["click 5th then shift-click 14th", async () => { await clickNth(4); await clickNth(13, ["Shift"]); }],
      ["delete the pick", async () => { await key("Delete"); }],
      ["scroll to the middle", async () => { await page.evaluate(() => { const s = document.getElementById("mestrip"); s.scrollTop = Math.round((s.scrollHeight - s.clientHeight) / 2); }); }],
      ["click a frame in the middle", async () => { await page.mouse.click(...await page.evaluate(() => { const s = document.getElementById("mestrip").getBoundingClientRect(); return [s.left + 260, s.top + 120]; })); }],
      ["delete x3", async () => { for (let k = 0; k < 3; k++) { await key("Delete"); await page.waitForTimeout(150); } }],
      ["left x30", async () => { for (let k = 0; k < 30; k++) { await key("ArrowLeft"); await page.waitForTimeout(40); } }],
      ["show left-out frames", async () => { await page.evaluate(() => document.getElementById("meshowout").click()); }],
      ["a target chip", async () => { await page.evaluate(() => { const c = document.querySelectorAll("#metargets button"); c[Math.min(1, c.length - 1)].click(); }); }],
      ["undo x2", async () => { await key("z", "Meta"); await page.waitForTimeout(200); await key("z", "Meta"); }],
      ["scroll to the end", async () => { await page.evaluate(() => { const s = document.getElementById("mestrip"); s.scrollTop = s.scrollHeight; }); }],
      ["pick all, let go", async () => { await key("a", "Meta"); await page.waitForTimeout(200); await key("Escape"); }],
      ["hide left-out frames", async () => { await page.evaluate(() => document.getElementById("meshowout").click()); }],
      ["other camera tab", async () => { await page.evaluate(() => { const t = [...document.querySelectorAll("#metabs button[role=tab]")], o = t.find(b => b.getAttribute("aria-selected") !== "true"); if (o) o.click(); }); }],
      ["big picture and back", async () => { await page.dblclick("#mecanvas"); await page.waitForTimeout(500); await page.dblclick("#mecanvas"); }],
    ];
    shots[tag] = [];
    let n = 0;
    for (const [name, fn] of steps) {
      await fn(); await settle();
      const f = `${out}/${tag}-${String(n++).padStart(2, "0")}.png`;
      await page.locator("#mecard").screenshot({ path: f });
      const s = await S(); shots[tag].push({ name, f, s });
      console.log(tag, name, JSON.stringify(s));
    }
    await ctx.close();
  }
  await br.close();
  fs.writeFileSync(`${out}/shots.json`, JSON.stringify(shots, null, 1));
})();
