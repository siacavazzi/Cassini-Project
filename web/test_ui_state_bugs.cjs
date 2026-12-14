// State bugs found by the UI audit (2026-12-10): each check drives the page into the state that went wrong.
//   1. jumping to a moment inside a long stretch without pictures: playback sped past it in a second or two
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
    await page.addInitScript(() => { try { localStorage.clear(); localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); localStorage.setItem("cassini-welcome", "1"); } catch (e) {} });
    await page.goto(`http://127.0.0.1:${port}/?${q}`);
    await page.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
    await page.waitForTimeout(2500);
    return page;
  };
  const shot = async (p, name) => { if (shots) await p.screenshot({ path: `${shots}/${name}.png` }); };

  let p = await open("t=2005-06-21T07:15:00&view=follow&speed=600&play=0"), r;

  // ---- 1. a moment inside a long stretch without pictures is not sped past ----
  // (the Titan flyby of 2006-08-18 lies in 35 h without pictures: the quiet-stretch speed-up passed it 1.6 s after the jump)
  r = await p.evaluate(async () => {
    // (data with moment_pictures.py's fields: a close flyby with no pictures at all; older data: that Titan flyby)
    const e = encounters.find(e => e.kind === "flyby" && e.no_pics && e.altitude_km < 5000 && e.body !== "SATURN")
      || encounters.find(e => e.kind === "flyby" && e.body === "TITAN" && Math.abs(e.et - utcToEt("2006-08-18T17:50:00")) < 3600);
    if (!e) return { skip: true };
    await jump(e);
    const at = [];
    for (let i = 0; i < 2; i++) { await new Promise(r => setTimeout(r, 2500)); at.push((state.et - e.et) / 3600); }
    setPlaying(false);
    return { at, speed: state.speed, mday: document.getElementById("mday").textContent };
  });
  if (r.skip) console.log("SKIP moment in a quiet stretch: no such flyby in this data");
  else {
    ok(r.at[1] < 0, `5 s after jumping to a flyby in a quiet stretch the clock is still before it (${r.at.map(v => v.toFixed(2)).join(", ")} h from closest approach at ${r.speed} s/s)`);
  }
  await shot(p, "1-moment-in-quiet");
  // (data with moment_pictures.py's fields) a flyby whose pictures are hours from it opens a minute before them, and
  // a pass the cameras never took is not in the list
  r = await p.evaluate(async () => {
    const e = encounters.find(e => e.kind === "flyby" && e.pics_et != null && e.pics_et < e.et);
    if (!e) return { skip: true };
    await jump(e); setPlaying(false);
    return { off: state.et - (e.pics_et - 60), hours: (e.et - e.pics_et) / 3600, body: e.body, hidden: encounters.filter(e => e.hide).length };
  });
  if (r.skip) console.log("SKIP moments open on their pictures: this data has no pics_et (run web/replay/moment_pictures.py on it)");
  else {
    ok(Math.abs(r.off) < 5, `a ${r.body} flyby with pictures ${r.hours.toFixed(1)} h before it opens a minute before them (${r.off.toFixed(1)} s off)`);
    ok(r.hidden === 0, `no never-photographed pass is in the moments (${r.hidden})`);
  }

  // ---- 2. a catalog file that fails is not asked for again at once ----
  r = await p.evaluate(() => {
    // a month far from the clock's, so its file is not loaded
    // (years from the clock, which the checks above moved)
    const at = state.et + (state.et < utcToEt("2011-01-01T00:00:00") ? 4 : -4) * 365 * 86400;
    const f = cassiniParts.files(at, at + 19 * 86400)[0];
    return f ? f.file : null;
  });
  if (!r) console.log("SKIP failing catalog file: no file four years from the clock");
  else {
    const name = r.split("/").pop();
    let asked = 0;
    await p.route(u => u.pathname.endsWith("/" + name), route => { asked++; route.abort(); });
    r = await p.evaluate(async file => {
      // (not timed: a slow page runs its timers late, and a loop that outlasts the retry time is asked again rightly)
      cassiniParts.cat(file);
      for (let i = 0; i < 100 && !(cassiniParts.failed && cassiniParts.failed(file)); i++) await new Promise(r => setTimeout(r, 100));
      for (let i = 0; i < 40; i++) cassiniParts.cat(file);
      await new Promise(r => setTimeout(r, 1000));
      return { cat: cassiniParts.cat(file), failed: cassiniParts.failed ? cassiniParts.failed(file) : null };
    }, r);
    ok(asked === 1, `a catalog file that fails is asked for once, not by every redraw (${asked} requests for 42 calls)`);
    ok(r.cat === null && r.failed === true, `the file is known to have failed (failed ${r.failed})`);
    await p.unroute(u => u.pathname.endsWith("/" + name));
  }

  // ---- 3. a cancelled pointer ends a highlight drag ----
  // (a pen: a finger on the timeline moves it and highlights nothing since 2026-12-13, tltouch.html; a pen's press is
  // cancelled by the browser as a finger's is)
  r = await p.evaluate(async () => {
    const tl = document.getElementById("tl"), b = tl.getBoundingClientRect(), y = b.top + b.height - 12, X = cassiniExport.state;
    cassiniExport.clear(true);
    const ev = (type, x) => tl.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: 7, pointerType: "pen", isPrimary: true, button: 0, buttons: type === "pointerup" || type === "pointercancel" ? 0 : 1 }));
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
