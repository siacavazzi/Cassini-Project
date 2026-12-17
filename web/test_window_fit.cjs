// A window the viewer moved, in a browser window smaller than the one it was placed in (UI audit 2026-12-14): the
// main window (the timeline) came back under the dock and off the bottom of the screen, on every reload.
//   1. a layout saved in a 1726 x 980 window, opened at 1726 x 836: the main window is above the dock, on the screen
//   2. the same from a layout saved before the window's size was kept with it
//   3. the browser window made shorter while the page is open
//   4. a layout saved at this size is left alone (a window parked low on purpose stays)
//   5. a window off the right edge is pulled back inside
// Run: node web/test_window_fit.cjs PORT [THREE_DIR]   (the port serving Cassini OS; needs no mission data: the
// windows and the dock are laid out before any of it loads, so it also runs from `python3 -m http.server` in
// web/cassini-os. SHOTS=dir saves a picture of each state)
const { chromium } = require("playwright");
const [port, three] = process.argv.slice(2);
const shots = process.env.SHOTS || "";
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) process.exitCode = 1; };
const moved = { left: "383px", top: "766px", width: "", height: "", min: false, zoomed: false };
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const open = async (layout, size) => {
    const ctx = await br.newContext({ viewport: size });
    const p = await ctx.newPage();
    if (three) await p.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
    await p.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
    // (once: the page saves its own layout as it runs, and a reload must find that one)
    await p.addInitScript(layout => { try { if (!sessionStorage.getItem("seeded")) { sessionStorage.setItem("seeded", "1"); localStorage.clear(); localStorage.setItem("cassini-welcome", "1"); if (layout) localStorage.setItem("cassini-os-layout-v2", JSON.stringify(layout)); } } catch (e) {} }, layout);
    await p.goto(`http://127.0.0.1:${port}/?t=2005-02-17T05:46:09&view=follow&play=0`, { waitUntil: "load" });
    await p.waitForFunction(() => !!window.cassiniWM && document.getElementById("appdock").offsetHeight > 0, null, { timeout: 60000 });
    await p.waitForTimeout(1500);
    return p;
  };
  const at = p => p.evaluate(() => { const R = id => { const b = document.getElementById(id).getBoundingClientRect(); return { top: Math.round(b.top), bottom: Math.round(b.bottom), left: Math.round(b.left), right: Math.round(b.right) }; };
    return { win: R("dock"), dock: R("appdock"), cam: R("imgcard"), H: innerHeight, W: innerWidth }; });
  const shot = async (p, name) => { if (shots) { await p.evaluate(() => document.body.classList.remove("idle", "idlehint")); await p.screenshot({ path: `${shots}/${name}.jpg`, type: "jpeg", quality: 80 }); } };
  const clear = r => r.win.bottom <= r.dock.top && r.win.top >= 23;

  // ---- 1. saved in a taller window ----
  let p = await open({ dock: moved, _view: [1726, 980] }, { width: 1726, height: 836 }), r = await at(p);
  ok(clear(r), `a main window placed in a 980 px tall window opens above the dock at 836 px (window ${r.win.top} to ${r.win.bottom}, dock from ${r.dock.top}, screen ${r.H})`);
  await shot(p, "1-saved-taller");
  await p.reload({ waitUntil: "load" }); await p.waitForTimeout(2000); r = await at(p);
  ok(clear(r), `and after a reload (window ${r.win.top} to ${r.win.bottom})`);
  await p.context().close();

  // ---- 2. a layout from before the size was kept ----
  p = await open({ dock: moved }, { width: 1726, height: 836 }); r = await at(p);
  ok(clear(r), `the same from a layout saved without its window size (window ${r.win.top} to ${r.win.bottom}, dock from ${r.dock.top})`);
  await p.context().close();

  // ---- 3. the browser window made shorter ----
  p = await open({ dock: moved, _view: [1726, 980] }, { width: 1726, height: 980 }); r = await at(p);
  ok(r.win.top === 766 && clear(r), `at 980 px the window is where it was put (top ${r.win.top})`);
  await p.setViewportSize({ width: 1726, height: 836 }); await p.waitForTimeout(800); r = await at(p);
  ok(clear(r), `made 836 px tall, the window moves up above the dock (window ${r.win.top} to ${r.win.bottom}, dock from ${r.dock.top})`);
  await p.context().close();

  // ---- 4. a place chosen at this size stays ----
  p = await open({ dock: { ...moved, top: "740px" }, _view: [1726, 836] }, { width: 1726, height: 836 }); r = await at(p);
  ok(r.win.top === 740, `a window parked low in a window of this size stays there (top ${r.win.top})`);
  await p.context().close();

  // ---- 5. off the right edge ----
  p = await open({ imgcard: { left: "1500px", top: "60px", width: "", height: "", min: false, zoomed: false }, _view: [1900, 980] }, { width: 1280, height: 836 }); r = await at(p);
  ok(r.cam.right <= r.W && r.cam.left >= 0, `a camera window placed at the right of a wider window is inside a narrower one (${r.cam.left} to ${r.cam.right} of ${r.W})`);
  await p.context().close();
  await br.close();
})().catch(e => { console.error(e); process.exit(1); });
