// First-visitor review fixes on a desktop (2026-12): the interface fades after 10 s, not 3.5 s, and not while the
// welcome is up; a first visit opens Moments under the wide-angle window at the top right (Sam 2026-12-13, PR 738); a highlight
// picked from the list puts the Highlights window away, plays that one only and names it under the menu bar; a menu
// opens over a picture in full view; a Moments chip with every type shown picks its type alone; a body's sessions
// read in plain words.
// Run: node web/test_first_screen.cjs http://127.0.0.1:PORT [THREE_DIR]
// (the port serving Cassini OS with replay data, a frame server or a fake one; THREE_DIR an `npm pack three@0.128.0`
// unpacked, for when the CDN is blocked)
const { chromium } = require("playwright");
const [base, three] = process.argv.slice(2);
let failed = 0;
const ok = (c, msg) => { console.log((c ? "ok   " : "FAIL ") + msg); if (!c) failed++; };
async function open(br, q, fresh) {
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(fresh => { localStorage.clear(); if (!fresh) { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", '{"tour":1,"tips":{}}'); } }, fresh);
  await page.goto(`${base}/${q}`);
  await page.waitForFunction("document.getElementById('loading') ? document.getElementById('loading').hidden : true", null, { timeout: 180000 });
  return [ctx, page];
}
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  // a first visit
  let [ctx, page] = await open(br, "?t=2005-02-17T03:30:00&play=1", true);
  await page.waitForSelector("#welcome:not([hidden])", { timeout: 15000 });
  ok(await page.evaluate("cassiniSettings.get('interface.idleDelay')") === 10, "the interface fades after 10 s by default");
  const [n, w, m] = await page.evaluate(() => ["imgcard", "wacard", "moments"].map(id => document.getElementById(id).getBoundingClientRect()));
  ok(await page.evaluate("!document.getElementById('moments').hidden && !document.getElementById('moments').dataset.min"), "a first visit opens Moments (PR 738)");
  ok(w.right > 1400 && w.left > n.right + 300, "the wide-angle window sits at the top right, clear of the middle");
  ok(Math.abs(m.left - w.left) < 2 && m.top >= w.bottom && m.top - w.bottom < 20, "Moments sits under the wide-angle window, as wide as it");
  await page.waitForTimeout(11500);
  ok(!(await page.evaluate("document.body.classList.contains('idle')")), "no fade while the welcome is up");
  await page.click('#welcome button[data-w="explore"]'); await page.mouse.move(700, 450);
  await page.waitForTimeout(5000);
  ok(!(await page.evaluate("document.body.classList.contains('idle')")), "still there 5 s after the pointer stops");
  await page.waitForTimeout(6500);
  ok(await page.evaluate("document.body.classList.contains('idle') && document.body.classList.contains('idlehint')"), "faded after 10 s, with the line that says how to bring it back");
  await page.mouse.move(600, 400); await page.waitForTimeout(200);
  ok(!(await page.evaluate("document.body.classList.contains('idle')")), "the pointer brings it back");
  await ctx.close();

  // a saved fade time at the old default follows the new default; another value stays
  for (const [v, want] of [[3.5, 10], [5, 5]]) {
    const c = await br.newContext(); const p = await c.newPage();
    if (three) await p.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
    await p.addInitScript(v => localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.idleDelay": v, "~defaults": { "interface.idleDelay": 3.5 } })), v);
    await p.goto(`${base}/?tour=0&play=0`);
    ok(await p.evaluate("cassiniSettings.get('interface.idleDelay')") === want, `a saved fade time of ${v} s reads ${want} s`);
    await c.close();
  }

  // a highlight picked from the list
  [ctx, page] = await open(br, "?t=2005-02-17T03:30:00&play=0&tour=0");
  await page.evaluate("cassiniSettings.set('interface.autohide', false)");
  await page.waitForFunction("cassiniHighlights.state.list.length > 0");
  await page.evaluate("cassiniHighlights.open()"); await page.waitForTimeout(500);
  await page.click("#hllist li:nth-child(9) button"); await page.waitForTimeout(1500);
  const h = await page.evaluate(() => ({ min: document.getElementById("hlcard").dataset.min, hidden: document.getElementById("hlcard").hidden, bar: !document.getElementById("hlbar").hidden,
    title: document.querySelector("#hlbar .hbt").textContent, one: cassiniHighlights.state.one, auto: cassiniHighlights.state.auto, label: cassiniHighlights.state.list[8].label }));
  ok(h.min === "1" && h.hidden, "the Highlights window goes into the dock when a highlight is picked");
  ok(h.bar && h.title === h.label, `the highlight playing is named under the menu bar (${h.title})`);
  ok(h.one && !h.auto, "a picked highlight plays on its own, not the whole reel");
  await page.click("#hlbarlist"); await page.waitForTimeout(600);
  ok(await page.evaluate("!document.getElementById('hlcard').hidden && document.getElementById('hlbar').hidden"), "All highlights brings the window back");
  // one short line: date and picture count, no camera codes or lengths (12-14, PR 740: less text)
  ok(await page.evaluate("[...document.querySelectorAll('#hllist .hlm')].every(e => /^\\d{1,2} \\w{3} \\d{4} · (?:[\\d,]+ pictures|Probe camera \\(ESA\\/NASA\\/JPL\\/UA\\))$/.test(e.textContent))"), "highlight lines read date and pictures only");

  // a menu over a picture in full view
  await page.evaluate("cassiniHighlights.close(); cassiniWM.full(document.getElementById('imgcard'), true)"); await page.waitForTimeout(300);
  await page.click("#menubar .menu:has(#hlmenu) > button"); await page.waitForTimeout(200);
  ok(await page.evaluate(() => { const b = document.querySelector("#hlmenu li:nth-child(5) button"), r = b.getBoundingClientRect(); return document.elementFromPoint(r.left + 20, r.top + r.height / 2)?.closest("#hlmenu") !== null; }), "a menu opens over a picture in full view");
  await page.keyboard.press("Escape"); await page.evaluate("cassiniWM.full(document.getElementById('imgcard'), false)");

  // Moments chips
  await page.evaluate("cassiniWM.restore(document.getElementById('moments'))"); await page.waitForTimeout(500);
  // (a short Moments window folds its chips behind its Filters button, moments.html)
  if (await page.evaluate("document.getElementById('moments').classList.contains('mshort')")) { await page.click("#mmore"); await page.waitForTimeout(200); }
  await page.click('#mtypes button[data-type="milestone"]'); await page.waitForTimeout(300);
  const types = await page.evaluate(() => [...new Set([...document.querySelectorAll("#mlist li[data-type]:not([hidden])")].map(li => li.dataset.type))]);
  ok(types.length === 1 && types[0] === "milestone", `with every type shown, Milestones shows the milestones alone (${types})`);
  await page.click('#mtypes button[data-type="milestone"]'); await page.waitForTimeout(300);
  ok(await page.evaluate(() => new Set([...document.querySelectorAll("#mlist li[data-type]")].map(li => li.dataset.type)).size > 2), "clicking it again shows every type");
  await ctx.close();

  // a body's sessions in plain words
  [ctx, page] = await open(br, "?t=2008-03-12T19:00:00&view=saturn&play=0&tour=0");
  await page.evaluate("cassiniBodyMode.enter('saturn')");
  await page.waitForFunction("document.querySelectorAll('#bmlist li[data-i]').length > 100", null, { timeout: 30000 });
  const names = await page.evaluate(() => [...document.querySelectorAll("#bmlist li[data-i] .o")].map(e => e.textContent));
  ok(!names.some(t => /\d{3}[A-Z]{2} /.test(t)), "no session row shows a camera-team code");
  ok(names.filter(t => t === "Imaging session").length < names.length * 0.3, `most sessions say what they were for (${names.filter(t => t !== "Imaging session").length} of ${names.length})`);
  await ctx.close();
  await br.close();
  console.log(failed ? `${failed} failed` : "all passed");
  process.exit(failed ? 1 : 0);
})();
