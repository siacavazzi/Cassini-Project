// State bugs found by the UI audit (2026-12-10): each check drives the page into the state that went wrong.
//   1. two jumps in a row: the first, finishing late, put its own speed and timeline span on the second moment
//   2. a catalog file that fails to load was asked for again by every redraw of the timeline
//   3. a highlight drag whose pointer the browser cancels went on following the pointer
//   4. I and O moved the film's marks under the Movie Editor while it was in front
//   5. Movie Editor > Copy link, on a page opened from a link with cut=, copied a link with two cut=; and cut= stayed
//      in the address after the editor closed
// Run: node web/test_ui_state_bugs.cjs PORT THREE_DIR
// (the port serving Cassini OS with replay data and a frame server or a fake one; THREE_DIR an `npm pack three@0.128.0`
// unpacked, for when the CDN is blocked; SHOTS=dir saves a picture of each state)
const { chromium } = require("playwright");
const [port, three] = process.argv.slice(2);
const shots = process.env.SHOTS || "";
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) process.exitCode = 1; };
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const open = async q => {
    const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await ctx.newPage(); page.errors = [];
    page.on("pageerror", e => { console.log("PAGEERROR", e.message); page.errors.push(e.message); });
    if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
    await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
    await page.addInitScript(() => { try { localStorage.clear(); localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); localStorage.setItem("cassini-os-welcomed", "1"); } catch (e) {} });
    await page.goto(`http://127.0.0.1:${port}/?${q}`);
    await page.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
    await page.waitForTimeout(2500);
    return page;
  };
  const shot = async (p, name) => { if (shots) await p.screenshot({ path: `${shots}/${name}.png` }); };

  // ---- 1. two jumps in a row ----
  let p = await open("t=2005-06-21T07:15:00&view=follow&speed=600&play=0");
  let r = await p.evaluate(async () => {
    // a far moment whose months are not loaded (Jupiter: an hour a second, a 30 day span), then a Titan flyby in
    // another year (10 min a second, 2 days)
    const far = encounters.find(e => e.kind === "flyby" && e.body === "JUPITER") || encounters.find(e => e.kind === "milestone");
    const near = encounters.filter(e => e.kind === "flyby" && e.body === "TITAN" && e.et > state.et + 400 * 86400)[0];
    if (!far || !near) return { skip: true };
    const a = jump(far), b = jump(near);
    await Promise.all([a, b]); await new Promise(r => setTimeout(r, 500));
    const w = document.getElementById("tl").clientWidth, x = etToX(near.et, w);
    return { speed: state.speed, x, w, span: xToEt(w, w) - xToEt(0, w), behind: near.et - state.et, far: far.label || far.body, near: near.body };
  });
  if (r.skip) console.log("SKIP two jumps: no such moments in this data");
  else {
    ok(r.speed === 600, `two jumps (${r.far}, then ${r.near}): the speed is the second moment's 10 min/s (${r.speed} s/s)`);
    ok(r.x > 0 && r.x < r.w && r.span < 5 * 86400, `the timeline shows the second moment (x ${Math.round(r.x)} of ${r.w}, span ${(r.span / 86400).toFixed(1)} days)`);
    ok(r.behind > 0 && r.behind < 4 * 3600, `the clock is just before the second moment (${Math.round(r.behind / 60)} min)`);
  }
  await shot(p, "1-two-jumps");

  // ---- 2. a catalog file that fails is not asked for again at once ----
  r = await p.evaluate(() => {
    // a month far from the clock's, so its file is not loaded
    const f = cassiniParts.files(utcToEt("2010-03-01T00:00:00"), utcToEt("2010-03-20T00:00:00"))[0];
    return f ? f.file : null;
  });
  if (!r) console.log("SKIP failing catalog file: no file for 2010-03");
  else {
    const name = r.split("/").pop();
    let asked = 0;
    await p.route(u => u.pathname.endsWith("/" + name), route => { asked++; route.abort(); });
    r = await p.evaluate(async file => {
      for (let i = 0; i < 40; i++) { cassiniParts.cat(file); await new Promise(r => setTimeout(r, 25)); }
      return { cat: cassiniParts.cat(file), failed: cassiniParts.failed ? cassiniParts.failed(file) : null };
    }, r);
    ok(asked === 1, `a catalog file that fails is asked for once in a second, not by every redraw (${asked} requests for 41 calls)`);
    ok(r.cat === null && r.failed === true, `the file is known to have failed (failed ${r.failed})`);
    await p.unroute(u => u.pathname.endsWith("/" + name));
  }

  // ---- 3. a cancelled pointer ends a highlight drag ----
  r = await p.evaluate(async () => {
    const tl = document.getElementById("tl"), b = tl.getBoundingClientRect(), y = b.top + b.height - 12, X = cassiniExport.state;
    cassiniExport.clear(true);
    const ev = (type, x) => tl.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: 7, pointerType: "touch", isPrimary: true, button: 0, buttons: type === "pointerup" || type === "pointercancel" ? 0 : 1 }));
    const x0 = b.left + b.width * 0.3;
    ev("pointerdown", x0); ev("pointermove", x0 + 30); ev("pointermove", x0 + 80);
    const during = [X.a, X.b];
    ev("pointercancel", x0 + 80);
    const kept = [X.a, X.b];
    ev("pointermove", x0 + 300);
    return { during, kept, after: [X.a, X.b] };
  });
  ok(r.during[0] != null && r.during[1] > r.during[0], `dragging on the timeline highlights a stretch (${Math.round(r.during[1] - r.during[0])} s)`);
  ok(r.after[0] === r.kept[0] && r.after[1] === r.kept[1], `after the pointer is cancelled the highlight no longer follows it (end moved ${Math.round((r.after[1] || 0) - (r.kept[1] || 0))} s)`);
  await shot(p, "3-cancelled-drag");
  await p.evaluate(() => cassiniExport.clear(true));

  // ---- 4. I and O with the Movie Editor in front ----
  r = await p.evaluate(async () => {
    const X = cassiniExport.state, a = state.et - 3600, b = state.et + 3600;
    cassiniMovieEdit.open({ a, b });
    await new Promise(r => setTimeout(r, 800));
    const card = document.getElementById("mecard"), front = !card.hidden && card.classList.contains("front");
    const before = [X.a, X.b], ex = document.getElementById("excard").hidden;
    for (const key of ["i", "o", "e"]) window.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "i", bubbles: true, cancelable: true }));
    return { front, before, after: [X.a, X.b], exWas: ex, exNow: document.getElementById("excard").hidden };
  });
  ok(r.front, "the Movie Editor is open and in front");
  ok(r.after[0] === r.before[0] && r.after[1] === r.before[1], `I and O leave the film's marks alone while the editor is in front (${r.before} -> ${r.after})`);
  ok(r.exNow === r.exWas, "E does not open the Export window over the editor");
  await shot(p, "4-keys-in-editor");
  await p.evaluate(() => cassiniMovieEdit.close());
  await p.context().close();

  // ---- 5. Copy link on a page opened with cut= ----
  const cut = "from=2005-06-21T06:00:00&until=2005-06-21T09:00:00";
  p = await open(`t=2005-06-21T07:15:00&view=follow&speed=600&play=0&cut=${encodeURIComponent(cut)}`);
  await p.waitForFunction("!document.getElementById('mecard').hidden", null, { timeout: 30000 }).catch(() => {});
  r = await p.evaluate(async () => {
    const card = document.getElementById("mecard");
    let copied = "";
    try { Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async t => { copied = t; } } }); } catch (e) {}
    const was = window.prompt; window.prompt = (m, t) => { copied = t; return null; };
    document.getElementById("mecopy").click();
    await new Promise(r => setTimeout(r, 300));
    window.prompt = was;
    const open = !card.hidden;
    cassiniMovieEdit.close();
    await new Promise(r => setTimeout(r, 1200));
    return { open, copied, cuts: (copied.match(/[?&]cut=/g) || []).length, search: location.search };
  });
  ok(r.open, "a link with cut= opens the Movie Editor");
  ok(r.cuts === 1, `Copy link gives a link with one cut= (${r.cuts}): ${r.copied.slice(0, 160)}`);
  ok(!/[?&]cut=/.test(r.search), `cut= leaves the address when the editor closes (${r.search.slice(0, 120)})`);
  await shot(p, "5-copy-link");
  ok(!p.errors.length, `no page errors (${p.errors.length})`);
  await br.close();
})().catch(e => { console.log("FAIL test crashed: " + (e.stack || e)); process.exit(1); });
