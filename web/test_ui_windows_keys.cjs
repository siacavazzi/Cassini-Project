// Work windows and the keyboard (UI audit 2026-12-10):
//   1. with Settings, the Gallery or Cassini Studio in front, F, H, M, comma, period and Space no longer act on the
//      viewer behind (full view, Highlights, movie mode, the speed, the clock)
//   2. Escape closes the Gallery when its list is showing
//   3. Cassini Studio closed while it holds a movie's look opens again as the picture editor
// Not checked here (tried by hand, evidence/ui-audit-pr2): About and the Movie Editor in front, the Movie Editor
// closed while cropping, the phone's empty Gallery text.
// Run: node web/test_ui_windows_keys.cjs PORT THREE_DIR   (as web/test_ui_state_bugs.cjs)
const { chromium } = require("playwright");
const [port, three] = process.argv.slice(2);
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) process.exitCode = 1; };
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage(); const errors = [];
  p.on("pageerror", e => { console.log("PAGEERROR", e.message); errors.push(e.message); });
  if (three) await p.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await p.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await p.addInitScript(() => { try { localStorage.clear(); localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); } catch (e) {} });
  await p.goto(`http://127.0.0.1:${port}/?t=2005-06-21T07:15:00&view=follow&speed=600&play=0`);
  await p.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
  await p.waitForTimeout(2500);
  const snap = () => p.evaluate(() => ({ full: !!document.querySelector(".win.full"), hl: !document.getElementById("hlcard").hidden, movie: !!(window.cassiniMovie && cassiniMovie.on), speed: state.speed, playing: state.playing }));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  // ---- 1. keys behind a work window ----
  for (const [name, open, id] of [["Settings", "cassiniSettings.open()", "settings"], ["Gallery", "cassiniGallery.open()", "galcard"], ["Cassini Studio", "cassiniStudio.open()", "stucard"]]) {
    await p.evaluate(open); await p.waitForTimeout(500);
    const front = await p.evaluate(id => { const w = document.getElementById(id); return !w.hidden && w.classList.contains("front"); }, id);
    const before = await snap();
    for (const key of ["f", "h", "m", ",", ".", " "]) { await p.evaluate(key => document.body.dispatchEvent(new KeyboardEvent("keydown", { key, code: key === " " ? "Space" : "", bubbles: true, cancelable: true })), key); await p.waitForTimeout(150); }
    const after = await snap();
    ok(front && same(before, after), `${name} in front: F, H, M, comma, period and Space leave the viewer behind as it was (${JSON.stringify(after)})`);
    // put back whatever a key changed, and close the window
    await p.evaluate(({ before, id }) => { if (window.cassiniMovie && cassiniMovie.on) cassiniMovie.stop(); const f = document.querySelector(".win.full"); if (f) f.classList.remove("full"); document.getElementById("hlcard").hidden = true; setSpeed(before.speed); setPlaying(false);
      const w = document.getElementById(id); const c = w.querySelector(".close"); if (c) c.click(); else w.hidden = true; }, { before, id });
    await p.waitForTimeout(300);
  }
  // with no work window in front the keys still work
  let r = await p.evaluate(async () => { const s = state.speed; document.body.dispatchEvent(new KeyboardEvent("keydown", { key: ".", bubbles: true, cancelable: true })); await new Promise(r => setTimeout(r, 200)); const up = state.speed; setSpeed(s); return { s, up }; });
  ok(r.up > r.s, `with no such window in front, period still speeds the clock up (${r.s} -> ${r.up})`);

  // ---- 2. Escape closes the Gallery ----
  await p.evaluate("cassiniGallery.open()"); await p.waitForTimeout(400);
  await p.evaluate(() => document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }))); await p.waitForTimeout(300);
  ok(await p.evaluate("document.getElementById('galcard').hidden"), "Escape closes the Gallery");

  // ---- 3. Studio closed in a movie's look mode ----
  r = await p.evaluate(async () => {
    const c = document.createElement("canvas"); c.width = c.height = 64; c.getContext("2d").fillRect(0, 0, 64, 64);
    const blob = await new Promise(r => c.toBlob(r, "image/png"));
    let used = 0;
    await cassiniStudio.open({ kind: "picture", blob, look: () => { used++; }, lookLabel: "Use for the movie" });
    const during = document.getElementById("stusave").textContent;
    cassiniStudio.close(); cassiniStudio.open();
    await new Promise(r => setTimeout(r, 200));
    const after = document.getElementById("stusave").textContent, crop = document.querySelector('#stutabs [data-v="crop"]').hidden;
    cassiniStudio.close();
    return { during, after, crop, used };
  });
  ok(r.during === "Use for the movie" && r.after === "Save to Gallery" && !r.crop, `Studio closed in a movie's look mode opens again as the picture editor ("${r.during}" -> "${r.after}", crop tab hidden ${r.crop})`);

  ok(!errors.length, `no page errors (${errors.length})`);
  await br.close();
})().catch(e => { console.log("FAIL test crashed: " + (e.stack || e)); process.exit(1); });
