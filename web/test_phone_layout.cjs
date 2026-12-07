// The phone layout in portrait (phone.html; Sam 2026-12-07, the layout he picked as "A3"): the camera pictures sit at the
// top and change size by what the cameras are doing. Both cameras busy: one big, one small, a tap on the small one swaps
// them and a tap on the big one opens it full screen. One busy: its picture alone, with a line for the other camera's
// next picture. A picture stays up until the next one replaces it; only after hours without one do the pictures fold
// into one line that names the next picture, with a button that goes there. The replay controls are
// a short drawer whose handle opens the rest, and the 3D view centers on the room between the pictures and the drawer.
// The rest of the interface fits a phone too: the menu bar is one menu, the dock is five named tabs, and every other
// window (Highlights, Gallery, Settings, About, Worlds) is a sheet with a close button, one at a time.
// Sideways (landscape) keeps the pictures down the left edge; the desktop is as it was.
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
  ok(!(await shown(page, "#prev")) && !(await shown(page, "#tlzoom")) && await shown(page, "#play") && !(await shown(page, "#phmom")) && await shown(page, "#tl") && await shown(page, "#clock") && await shown(page, "#speedv"),
    "the drawer shows play, the clock, the speed and the timeline (the list button is the Moments tab now)");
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

  // between visits (18:05: the last pictures were at 17:49, the next come at 18:21) the pictures stay up: a picture
  // is there until the next one replaces it (Sam, 2026-12-07: folding after each visit made them come and go)
  await at(page, "2005-10-11T18:05:00");
  ok(await roles(page) === "ph-big,ph-small" && await shown(page, "#imgcard") && await shown(page, "#wacard") && !(await shown(page, "#phnote")), "between two visits both pictures stay up");
  await at(page, "2005-10-11T19:30:00");
  ok(await roles(page) === "ph-big,ph-small", "and an hour after the flyby's last picture they are still up");
  // only when the windows themselves have let go (the day before: the last pictures are 16 and 29 hours old) is
  // there one line, with a button
  await at(page, "2005-10-10T12:00:00", 2000);
  ok(await roles(page) === "ph-fold,ph-fold" && !(await shown(page, "#imgcard")) && !(await shown(page, "#wacard")), "after many hours without a picture both fold away");
  ok(await shown(page, "#phnote") && /^Next: .+ in 7 h \d+ min$/.test((await page.textContent("#phnote b")).trim()), `the line names the next picture: "${(await page.textContent("#phnote b")).trim()}"`);
  await page.tap("#phnote button"); await page.waitForTimeout(600);
  const went = await page.evaluate("state.et");
  ok(went > et("2005-10-10T19:00:00") && went < et("2005-10-10T19:20:00"), "Go to it puts the clock just before that picture");
  await page.evaluate("setTime(state.et + 45)"); await page.waitForTimeout(1500);
  ok(/ph-(solo|big)/.test(await roles(page)), `and the picture opens as it arrives (${await roles(page)})`);

  // one camera busy (26 Apr 2017, the first dive: wide-angle only)
  await page.close();
  page = await open(br, "iPhone 13", "t=2017-04-26T08:05:01&view=follow");
  ok(await roles(page) === "ph-fold,ph-solo", `one camera busy: its picture alone (${await roles(page)})`);
  w = await box(page, "#wacard");
  ok(w.w > vw * .68 && w.w < vw * .8 && Math.abs(w.x + w.w / 2 - vw / 2) < 2, `the picture is ${Math.round(w.w / vw * 100)}% of the width, centered`);
  ok(await shown(page, "#phpill") && /^Narrow camera: next picture in 6 h \d+ min$/.test((await page.textContent("#phpill")).trim()), `the other camera's next picture is on a line under it: "${(await page.textContent("#phpill")).trim()}"`);
  const pill = await box(page, "#phpill"), dk = await box(page, "#dock");
  ok(pill.y >= w.b && pill.b < dk.y, "that line sits between the picture and the drawer");
  // after the visit's last picture (09:09, the sky frames after the dive) the picture stays up
  await at(page, "2017-04-26T09:40:00");
  ok(await roles(page) === "ph-fold,ph-solo" && await shown(page, "#wacard") && !(await shown(page, "#phnote")), "half an hour after the last picture of the visit the picture is still up");
  await at(page, "2017-04-26T14:00:00");
  ok(await roles(page) === "ph-fold,ph-solo", "and five hours after it too");
  await page.close();

  // ---- the rest of the interface on a phone (Sam, 2026-12-07: menus ran off the screen, the dock scrolled sideways) ----
  page = await open(br, "iPhone 13", "t=2005-10-11T17:30:10&view=follow");
  const inside = (page, sel) => page.evaluate(s => [...document.querySelectorAll(s)].filter(e => { const c = getComputedStyle(e); return c.display !== "none" && c.visibility !== "hidden" && e.getBoundingClientRect().width > 0; })
    .every(e => { const r = e.getBoundingClientRect(); return r.left >= -1 && r.right <= innerWidth + 1; }), sel);
  const tap = async (sel, wait = 600) => { await page.tap(sel); await page.waitForTimeout(wait); };
  // the menu bar: one button, the sound and Settings, all on the screen
  ok(await page.evaluate("document.getElementById('menubar').scrollWidth <= innerWidth") && await inside(page, "#menubar *"), "the menu bar fits the screen: nothing in it is off the right edge");
  ok(await shown(page, "#sgear") && await shown(page, "#ssound") && await page.evaluate("[...document.querySelectorAll('#menubar .menu:not(.app) > button')].every(b => getComputedStyle(b).display === 'none')"),
    "it shows the Cassini OS button, the sound and Settings; the desktop's row of menus is folded into that button");
  await tap("#menubar .menu.app > button");
  ok(await inside(page, "#menubar li button") && await shown(page, '[data-act="about"]') && await shown(page, "#gomovie") && await shown(page, "#hlall") && await shown(page, '[data-win="imgcard"]'),
    "a tap opens one menu with every menu's items in it, each inside the screen");
  ok(!(await shown(page, "#gomovieedit")) && !(await shown(page, "#goexport")) && !(await shown(page, '#gomenu [data-act="go"]')) && !(await shown(page, "#hlmenu [data-n]")),
    "the Movie Editor and Export Movie are left to the desktop; the worlds and the highlights are not listed twice");
  await tap('[data-act="about"]', 900);
  ok(!(await page.evaluate("!!document.querySelector('.menu.open')")) && await shown(page, "#about"), "an item closes the menu and does its job (About opens)");
  let sh = await box(page, "#about");
  const menuH = await page.evaluate("document.getElementById('menubar').getBoundingClientRect().bottom"), tabs = await box(page, "#appdock");
  ok(sh.x >= 0 && sh.x + sh.w <= vw && sh.y >= menuH && sh.b <= tabs.y, "About is a sheet between the menu bar and the tabs");
  const x = await box(page, "#about > .titlebar .close");
  ok(x.w >= 30 && x.h >= 30 && x.x + x.w <= vw, `its close button is ${Math.round(x.w)} px, on the right`);
  ok(!(await shown(page, "#phcap")) && !(await shown(page, "#phnote")) && !(await shown(page, "#phpill")), "the notes that go with the pictures stay under a sheet");
  // the tabs: five, named, none off the screen
  const tabNames = await page.evaluate(() => [...document.querySelectorAll("#appdock .dk")].filter(b => getComputedStyle(b).display !== "none").map(b => getComputedStyle(b, "::after").content.replace(/"/g, "")));
  ok(tabNames.join(",") === "Cassini,Worlds,Moments,Highlights,Gallery" && await inside(page, "#appdock .dk") && await page.evaluate("(d => d.scrollWidth <= d.clientWidth + 1)(document.getElementById('appdock'))"),
    `the bar at the bottom is five named tabs that fit, with no sideways scrolling (${tabNames.join(", ")})`);
  // one sheet at a time
  await tap('#appdock [data-key="app:highlights"]', 900);
  ok(await shown(page, "#hlcard") && !(await shown(page, "#about")), "the Highlights tab opens Highlights and puts About away: one sheet at a time");
  sh = await box(page, "#hlcard");
  ok(sh.x >= 0 && sh.x + sh.w <= vw && sh.y >= menuH && sh.b <= tabs.y && await inside(page, "#hllist li button, #hllist .hlt, #hllist .hlw"), "Highlights fits the screen: no highlight is cut off at the side");
  await tap("#hllist li:nth-child(8) button", 2500);
  ok(!(await shown(page, "#hlcard")) && await shown(page, "#hlbar") && await inside(page, "#hlbar, #hlbar *"), "a tap on a highlight plays it: the sheet steps aside and a line over the controls says what is playing");
  const bar = await box(page, "#hlbar"), dk2 = await box(page, "#dock");
  ok(bar.b <= dk2.y + 1 && /Dione/.test(await page.textContent("#hlbar .hbt")), "that line sits just over the drawer and names the highlight");
  await tap("#hlbarstop");
  await tap("#play", 300);
  // Worlds: a sheet of every body; one tap is that world's view, Cassini brings the mission back
  await tap('#appdock [data-key="app:bodies"]', 900);
  ok(await shown(page, "#dkfolder") && await inside(page, "#dkfolder, #dkfolder button") && await shown(page, "#dkfolder .fx"), "Worlds opens every body as a sheet with a close button");
  await tap('#dkfolder button[data-body="SATURN"]', 1500);
  ok(await page.evaluate("window.cassiniBodyMode && cassiniBodyMode.name") === "SATURN" && !(await shown(page, "#dkfolder")), "a tap on Saturn opens Saturn's view");
  await tap('#appdock [data-key="body:CASSINI"]', 1200);
  ok(!(await page.evaluate("window.cassiniBodyMode && cassiniBodyMode.name")), "the Cassini tab brings the mission back");
  // Moments: the tab opens the list; Settings (the gear) puts it away
  await tap('#appdock [data-key="app:moments"]');
  ok(await page.evaluate("!document.getElementById('moments').classList.contains('closed')") && await inside(page, "#moments, #moments button"), "the Moments tab opens the list");
  await tap("#sgear", 900);
  ok(await shown(page, "#settings") && await page.evaluate("document.getElementById('moments').classList.contains('closed')") && await inside(page, "#settings nav button"), "Settings opens as a sheet over it, its sections wrapped onto the screen");
  await page.close();

  // a small phone (320 px): the same, nothing off the side
  let ctxS = await br.newContext({ ...devices["iPhone SE"], viewport: { width: 320, height: 568 } });
  page = await ctxS.newPage();
  if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(() => { try { localStorage.setItem("cassini-os-welcome", "1"); } catch (e) {} });
  await page.goto(`${base}/?t=2005-10-11T17:30:10&view=follow&play=0&tour=0`);
  await page.waitForFunction("document.getElementById('loading') ? document.getElementById('loading').hidden : true", null, { timeout: 180000 });
  await page.waitForTimeout(2500);
  ok(await inside(page, "#menubar *") && await inside(page, "#appdock .dk") && await inside(page, "#dock, #dock #clock, #dock #speedtool"), "320 px wide: the menu bar, the drawer and the tabs fit");
  await page.close();

  // ---- sideways: the pictures down the left edge as before; the same short drawer, tabs and sheets ----
  page = await open(br, "iPhone 13 landscape", "t=2005-10-11T17:30:10&view=follow");
  ok(await roles(page) === "none,none" && !(await shown(page, "#phcap")) && !(await shown(page, "#phnote")), "sideways: the pictures are stacked down the left edge, with no notes");
  ok(await shown(page, "#phgrab") && !(await shown(page, "#prev")) && await shown(page, "#play") && await page.evaluate("!camera.view || !camera.view.enabled"), "sideways: the short drawer, and no shift of the view");
  await page.tap('#appdock [data-key="app:highlights"]'); await page.waitForTimeout(900);
  const lh = await box(page, "#hlcard"), ln = await box(page, "#imgcard");
  ok(lh.x >= ln.x + ln.w && lh.h > 150 && lh.x + lh.w <= await page.evaluate("innerWidth"), `sideways: Highlights is a sheet beside the pictures (${Math.round(lh.w)} by ${Math.round(lh.h)} px)`);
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
