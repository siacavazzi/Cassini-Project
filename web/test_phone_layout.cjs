// The phone layout in portrait (phone.html; Sam 2026-12-07, the layout he picked as "A3"): the camera pictures sit at the
// top and change size by what the cameras are doing. Both cameras busy: one big, one small, a tap on the small one swaps
// them and a tap on the big one opens it full screen. One busy: its picture alone, with a line for the other camera's
// next picture. Neither: one line that names the next picture, with a button that goes there. The replay controls are
// a short drawer whose handle opens the rest, and the 3D view centers on the room between the pictures and the drawer.
// Sideways (landscape) and the desktop are as they were.
// Run: node web/test_phone_layout.cjs http://127.0.0.1:PORT [THREE_DIR]
// (the port serving Cassini OS with replay data for 2005 and 2017, a frame server or a fake one; THREE_DIR an
// `npm pack three@0.128.0` unpacked, for when the CDN is blocked)
const { chromium, devices } = require("playwright");
const [base, three] = process.argv.slice(2);
let failed = 0;
const ok = (c, msg) => { console.log((c ? "ok   " : "FAIL ") + msg); if (!c) failed++; };
const J2000 = Date.UTC(2000, 0, 1, 12), et = s => (Date.parse(s + "Z") - J2000) / 1000 + 69.18;

async function open(br, device, q) {
  const ctx = await br.newContext({ ...devices[device] });
  const page = await ctx.newPage();
  page.on("pageerror", e => { console.log("PAGEERROR", e.message.slice(0, 200)); failed++; });
  if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(() => { try { localStorage.setItem("cassini-os-welcome", "1"); } catch (e) {} });
  await page.goto(`${base}/?${q}&play=0&tour=0`);
  await page.waitForFunction("document.getElementById('loading') ? document.getElementById('loading').hidden : true", null, { timeout: 180000 });
  await page.evaluate("window.cassiniSettings && cassiniSettings.set('interface.autohide', false)");
  await page.waitForFunction("window.cassiniFeeds && typeof catalog !== 'undefined' && catalog && catalog.byCam && catalog.byCam.N", null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  return page;
}
const roles = page => page.evaluate(() => ["imgcard", "wacard"].map(i => ["ph-big", "ph-small", "ph-solo", "ph-fold"].find(r => document.getElementById(i).classList.contains(r)) || "none").join(","));
const box = (page, sel) => page.evaluate(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height, b: r.bottom }; }, sel);
const shown = (page, sel) => page.evaluate(s => { const e = document.querySelector(s); return !!e && !e.hidden && getComputedStyle(e).visibility !== "hidden" && e.getBoundingClientRect().width > 0; }, sel);
const at = async (page, t, wait = 1200) => { await page.evaluate(e => setTime(e), et(t)); await page.waitForTimeout(wait); };

(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });

  // ---- portrait ----
  let page = await open(br, "iPhone 13", "t=2005-10-11T17:30:10&view=follow");
  const vw = await page.evaluate("innerWidth");
  // both cameras busy (Dione flyby: narrow- and wide-angle frames within the minute)
  ok(await roles(page) === "ph-big,ph-small", `both cameras busy: narrow big, wide small (${await roles(page)})`);
  let n = await box(page, "#imgcard"), w = await box(page, "#wacard");
  ok(n.w > w.w * 2 && Math.abs(n.w + w.w - vw) < 40 && w.x > n.x + n.w, `side by side across the screen: ${Math.round(n.w)} and ${Math.round(w.w)} of ${vw} px`);
  ok(Math.abs(n.w - n.h) < 3 && Math.abs(w.w - w.h) < 3, "both pictures are square, with no window chrome around them");
  ok(await shown(page, "#phcap") && !(await shown(page, "#phnote")) && !(await shown(page, "#phpill")), "the big picture's caption is under the small one; no folded line, no pill");
  ok((await page.textContent("#phcap b")).trim() === "Dione", "the caption names the target");
  // a tap on the small one swaps; it never opens full screen
  await page.tap("#wacard .well"); await page.waitForTimeout(900);
  ok(await roles(page) === "ph-small,ph-big" && !(await page.evaluate("!!document.querySelector('.win.full')")), "a tap on the small picture swaps the two");
  ok((await box(page, "#wacard")).w > (await box(page, "#imgcard")).w * 2, "the wide-angle picture is the big one now");
  ok(await page.evaluate("localStorage.getItem('cassini-os-phone-big')") === "W", "the choice is remembered");
  await page.tap("#imgcard .well"); await page.waitForTimeout(900);
  ok(await roles(page) === "ph-big,ph-small", "a second tap swaps back");
  // a tap on the big one is full screen, as before
  await page.tap("#imgcard .well"); await page.waitForTimeout(700);
  ok(await page.evaluate("document.getElementById('imgcard').classList.contains('full')"), "a tap on the big picture opens it full screen");
  ok(!(await shown(page, "#phcap")), "the caption box is away while a picture is full screen");
  await page.tap("#imgcard .well"); await page.waitForTimeout(700);
  ok(!(await page.evaluate("document.getElementById('imgcard').classList.contains('full')")), "and a second tap closes it");

  // the drawer: short by default, the handle opens the rest
  const d0 = await box(page, "#dock");
  ok(!(await shown(page, "#prev")) && !(await shown(page, "#tlzoom")) && await shown(page, "#play") && await shown(page, "#phmom") && await shown(page, "#tl") && await shown(page, "#clock") && await shown(page, "#speedv"),
    "the drawer shows play, the list button, the clock, the speed and the timeline");
  await page.tap("#phgrab"); await page.waitForTimeout(500);
  const d1 = await box(page, "#dock");
  ok(await shown(page, "#prev") && await shown(page, "#tlzoom") && d1.h > d0.h + 40, `the handle opens the rest of the controls (${Math.round(d0.h)} to ${Math.round(d1.h)} px)`);
  await page.tap("#phgrab"); await page.waitForTimeout(500);
  ok(Math.abs((await box(page, "#dock")).h - d0.h) < 2, "and closes them again");
  await page.tap("#speedtool"); await page.waitForTimeout(400);
  ok(await page.evaluate("document.getElementById('dock').classList.contains('phmore')") && (await shown(page, "#warp") || await shown(page, "#speed")), "a tap on the speed opens the controls, where the speed is set");
  await page.tap("#phgrab"); await page.waitForTimeout(400);

  // the 3D view centers between the pictures and the drawer
  await page.waitForTimeout(1200);
  const dock = await box(page, "#dock"); n = await box(page, "#imgcard");
  const off = await page.evaluate("camera.view && camera.view.enabled ? -camera.view.offsetY : 0"), ih = await page.evaluate("innerHeight");
  ok(Math.abs(off - ((n.b + dock.y) / 2 - ih / 2)) < 6 && off > 0, `the view is shifted ${Math.round(off)} px down, to the middle of the room between the pictures and the drawer`);
  ok(await page.evaluate("typeof closeCam === 'undefined' || closeCam.view === camera.view"), "the close-up camera shares the shift");

  // a quiet stretch (18:05: the last pictures were at 17:49, the next come at 18:21): one line, with a button
  await at(page, "2005-10-11T18:05:00");
  ok(await roles(page) === "ph-fold,ph-fold" && !(await shown(page, "#imgcard")) && !(await shown(page, "#wacard")), "a quiet stretch folds both pictures away");
  ok(await shown(page, "#phnote") && /^Next: Dione in 1[67] min$/.test((await page.textContent("#phnote b")).trim()), `the line names the next picture: "${(await page.textContent("#phnote b")).trim()}"`);
  await page.tap("#phnote button"); await page.waitForTimeout(600);
  const went = await page.evaluate("state.et");
  ok(went > et("2005-10-11T18:21:00") && went < et("2005-10-11T18:21:46"), "Go to it puts the clock just before that picture");
  await at(page, "2005-10-11T18:21:50");
  ok(await roles(page) === "ph-big,ph-small", "and the pictures open again as it arrives");

  // one camera busy (26 Apr 2017, the first dive: wide-angle only)
  await page.close();
  page = await open(br, "iPhone 13", "t=2017-04-26T08:05:01&view=follow");
  ok(await roles(page) === "ph-fold,ph-solo", `one camera busy: its picture alone (${await roles(page)})`);
  w = await box(page, "#wacard");
  ok(w.w > vw * .68 && w.w < vw * .8 && Math.abs(w.x + w.w / 2 - vw / 2) < 2, `the picture is ${Math.round(w.w / vw * 100)}% of the width, centered`);
  ok(await shown(page, "#phpill") && /^Narrow camera: next picture in 6 h \d+ min$/.test((await page.textContent("#phpill")).trim()), `the other camera's next picture is on a line under it: "${(await page.textContent("#phpill")).trim()}"`);
  const pill = await box(page, "#phpill"), dk = await box(page, "#dock");
  ok(pill.y >= w.b && pill.b < dk.y, "that line sits between the picture and the drawer");
  // soon after the visit's last picture (09:09, the sky frames after the dive) the window folds, long before the
  // six-hour "clear a quiet camera" time
  await at(page, "2017-04-26T09:40:00");
  ok(await roles(page) === "ph-fold,ph-fold" && await shown(page, "#phnote"), "half an hour after the last picture of the visit the picture has folded away");
  ok(await page.evaluate("!!document.querySelector('#wacard .well.has-frame')"), "(the window itself still holds that picture: the fold goes by the visit, not by the window)");
  await page.close();

  // ---- sideways: as before (no roles, no notes, the full controls) ----
  page = await open(br, "iPhone 13 landscape", "t=2005-10-11T17:30:10&view=follow");
  ok(await roles(page) === "none,none" && !(await shown(page, "#phcap")) && !(await shown(page, "#phnote")) && !(await shown(page, "#phgrab")), "sideways: the pictures and controls are laid out as before");
  ok(await shown(page, "#prev") && await page.evaluate("!camera.view || !camera.view.enabled"), "sideways: the full controls, and no shift of the view");
  await page.close();

  // ---- desktop: untouched ----
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
  page = await ctx.newPage();
  if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(() => { try { localStorage.setItem("cassini-os-welcome", "1"); } catch (e) {} });
  await page.goto(`${base}/?t=2005-10-11T18:05:00&view=follow&play=0&tour=0`);
  await page.waitForFunction("document.getElementById('loading') ? document.getElementById('loading').hidden : true", null, { timeout: 180000 });
  await page.waitForTimeout(2500);
  ok(!(await page.evaluate("document.body.classList.contains('phone')")) && await roles(page) === "none,none" && !(await shown(page, "#phnote")) && !(await shown(page, "#phgrab")), "desktop: no phone layout, no notes, no handle");
  ok(await shown(page, "#imgcard") && await shown(page, "#prev") && await page.evaluate("!camera.view || !camera.view.enabled"), "desktop: the camera windows and the full controls are up, the view is not shifted");

  await br.close();
  console.log(failed ? `${failed} FAILED` : "all passed");
  process.exit(failed ? 1 : 0);
})();
