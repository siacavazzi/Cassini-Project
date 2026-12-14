// The phone layout in portrait (phone.html; Sam 2026-12-07, the layout he picked as "A3"): the camera pictures sit at the
// top and change size by what the cameras are doing. Both cameras busy: one big, one small, a tap on the small one swaps
// them and a tap on the big one opens it full screen. One busy: its picture alone, with a line for the other camera's
// next picture. A picture stays up until the next one replaces it; only after hours without one do the pictures fold
// into one line that names the next picture, with a button that goes there. The replay controls are
// a short drawer whose handle opens the rest, and the 3D view centers on the room between the pictures and the drawer.
// The rest of the interface fits a phone too: the menu bar is one menu; the dock is a tab bar along the bottom edge
// (Cassini, Worlds, Moments, Highlights, Gallery) and each tab is a screen of its own, edge to edge, with no close
// button; Settings and About open the same way with one; one screen at a time. A finger on the timeline moves the
// timeline under a fixed middle line, the current moment (no stretch is highlighted: the Movie Editor stays on the desktop), the timeline names its moments, and a docked camera
// window is its picture and nothing else (no raw frames or filmstrip hanging under it).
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
const inside0 = (page, sel) => page.evaluate(s => [...document.querySelectorAll(s)].filter(e => { for (let p = e; p && p !== document.body; p = p.parentElement) { const c = getComputedStyle(p); if (c.display === "none" || c.visibility === "hidden") return false; } return e.getBoundingClientRect().width > 0; })
  .every(e => { const r = e.getBoundingClientRect(); return r.left >= -1 && r.right <= innerWidth + 1; }), sel);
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
  // the speed: a tap opens a small panel over the drawer (Slower, Faster, the steps between), not the whole drawer;
  // it closes with its X, a tap elsewhere, or by itself a few seconds after the last touch (Sam, 2026-12-13, PR 737)
  await page.tap("#speedtool"); await page.waitForTimeout(400);
  const sp0 = await page.textContent("#speedv");
  ok(await shown(page, "#phspeed") && !(await page.evaluate("document.getElementById('dock').classList.contains('phmore')")) && (await box(page, "#phspeed")).b <= (await box(page, "#dock")).y + 1,
    "a tap on the speed opens the speed panel over the drawer (the drawer stays short)");
  await page.tap('#phspeed [data-d="1"]'); await page.waitForTimeout(300);
  ok(await page.textContent("#speedv") !== sp0 && await page.textContent("#phspeed b") === await page.textContent("#speedv"), `Faster sets the speed (${sp0} to ${await page.textContent("#speedv")}), and the panel shows it`);
  await page.tap("#phspeed .phsp-x"); await page.waitForTimeout(300);
  ok(!(await shown(page, "#phspeed")), "its X closes it");
  await page.tap("#speedtool"); await page.waitForTimeout(4600);
  ok(!(await shown(page, "#phspeed")), "and it closes by itself after four seconds untouched");
  await page.evaluate("window.cassiniWarp && cassiniWarp.step(-1)");   // (back to the speed it had)
  await page.tap("#phgrab"); await page.waitForTimeout(500);
  // the open drawer's timeline is taller, and its canvas is drawn at that height (not stretched)
  const tlShape = () => page.evaluate("(t => ({ css: t.clientHeight, drawn: t.height / t.width * t.clientWidth }))(document.getElementById('tl'))");
  const tlOpen = await tlShape();
  ok(tlOpen.css >= 100 && Math.abs(tlOpen.drawn - tlOpen.css) <= 1.5, `the open drawer's timeline is ${tlOpen.css} px tall, drawn at that height (not stretched)`);
  ok(await page.evaluate("(e => e.scrollWidth <= e.clientWidth + 1)(document.querySelector('#dock .clockbox .sub'))"), "the line under the clock is whole in the open drawer");
  await page.tap("#phfold"); await page.waitForTimeout(400);
  ok(!(await page.evaluate("document.getElementById('dock').classList.contains('phmore')")), "the open drawer's fold button closes it");
  // the timeline: tall enough for the moments' names, and the line under the clock is not cut off
  const tlBox = await box(page, "#tl");
  ok(tlBox.h >= 76 && Math.abs((await tlShape()).drawn - tlBox.h) <= 1.5, `the timeline is ${Math.round(tlBox.h)} px tall: room for the moments' names over the camera rows`);
  ok(await page.evaluate("(e => e.scrollWidth <= e.clientWidth + 1 && e.getBoundingClientRect().right <= innerWidth)(document.querySelector('#dock .clockbox .sub'))") && /km/.test(await page.textContent("#rel")),
    "the line under the clock says where Cassini is, whole (it wraps, no \"...\")");
  // a finger on the timeline moves the timeline (Sam, 2026-12-13, PR 737; tltouch.html): the current moment is the line
  // in the middle and the strip slides under the finger, so a drag goes on into earlier and later sections; the clock
  // is the time under the middle line. A drag to the right goes back in time by about as much as the finger moved
  await page.waitForTimeout(300);
  const et0 = await page.evaluate("state.et"), v0 = await page.evaluate("state.view[0]");
  const cdp = await page.context().newCDPSession(page), ty = Math.round(tlBox.y + tlBox.h * .7), tx = f => Math.round(tlBox.x + tlBox.w * f);
  const want = await page.evaluate(f => { const w = document.getElementById("tl").clientWidth; return xToEt(etToX(state.et, w) - f * w, w); }, .4);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: tx(.3), y: ty }] });
  for (let i = 1; i <= 8; i++) { await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: tx(.3 + i * .05), y: ty }] }); await page.waitForTimeout(20); }
  await page.waitForTimeout(200);   // held still before lifting: a drag, not a flick
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); await page.waitForTimeout(500);
  const et1 = await page.evaluate("state.et"), v1 = await page.evaluate("state.view[0]"), mid = await page.evaluate("(w => etToX(state.et, w) / w)(document.getElementById('tl').clientWidth)");
  const span = await page.evaluate("state.view[1] - state.view[0]");
  ok(et1 < et0 - 86400 && Math.abs(et1 - want) < span * 0.05, `a drag to the right goes back in time: the clock went ${((et1 - et0) / 86400).toFixed(1)} days (finger moved ${((want - et0) / 86400).toFixed(1)} days' worth)`);
  ok(v1 < v0 - 86400 && Math.abs(mid - .5) < .02, `the timeline moved with the finger (its start ${((v1 - v0) / 86400).toFixed(1)} days) and the clock is on the middle line (${mid.toFixed(3)})`);
  const et2 = await page.evaluate("state.et");
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: tx(.85), y: ty }] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); await page.waitForTimeout(1500);
  const mid2 = await page.evaluate("(w => etToX(state.et, w) / w)(document.getElementById('tl').clientWidth)");
  ok(await page.evaluate("state.et") > et2 && Math.abs(mid2 - .5) < .02, `a tap goes to the moment tapped and brings it to the middle (${mid2.toFixed(3)})`);
  ok(!(await shown(page, "#segbar")) && !(await shown(page, "#seghint")) && await inside0(page, "#dock *"), "no stretch is highlighted and no Edit bar opens (the Movie Editor is on the desktop); nothing in the drawer is off the screen");
  await at(page, "2005-10-11T17:30:10");

  // a docked camera window is its picture and nothing else: a pass's filmstrip and a color set's raw frames are in
  // the full view (Sam, 2026-12-07: the raw frames hung under the notes and the drawer)
  await page.evaluate(() => { for (const w of document.querySelectorAll("#imgcard, #wacard")) { const f = w.querySelector(".filmstrip"), c = w.querySelector(".chans"); if (f) { f.classList.add("on"); if (!f.children.length) f.innerHTML = "<b style='display:block;height:48px'>raw</b>".repeat(6); } if (c) c.classList.add("on"); } });
  await page.waitForTimeout(300);
  const strip = await page.evaluate(() => ["imgcard", "wacard"].map(i => { const w = document.getElementById(i), well = w.querySelector(".well").getBoundingClientRect(), r = w.getBoundingClientRect();
    return [...w.querySelectorAll(".filmstrip, .chans, .capline, .levels, .info")].every(e => getComputedStyle(e).display === "none") && r.bottom - well.bottom < 3; }));
  ok(strip[0] && strip[1], "docked: the filmstrip, the raw frames, the caption and the levels are hidden, and each window ends at its picture");
  await page.tap("#imgcard .well"); await page.waitForTimeout(2300);
  ok(await page.evaluate("(f => { f.classList.add('on'); return getComputedStyle(f).display !== 'none'; })(document.querySelector('#imgcard .filmstrip'))"), "full view: the filmstrip is there");
  const fb = await page.evaluate(() => [...document.querySelectorAll("#imgcard > .titlebar :is(.fullbtn, .winopt, .galadd, .flagbtn)")].filter(b => getComputedStyle(b).display !== "none").map(b => { const r = b.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.width), Math.round(r.height)]; }).sort((a, b) => a[0] - b[0]));
  ok(fb.length >= 3 && fb.every(b => b[2] >= 30 && b[3] >= 30 && b[1] <= vw) && fb.every((b, i) => !i || b[0] >= fb[i - 1][1]), `full view: ${fb.length} title-bar buttons, each 32 px, side by side on the screen`);
  ok(await page.evaluate("getComputedStyle(document.querySelector('#imgcard .shottag')).display === 'none' && [...document.querySelectorAll('#imgcard .capline, #imgcard .capline *')].every(e => e.scrollWidth <= e.clientWidth + 1 || getComputedStyle(e).overflowX === 'visible')"),
    "full view: the picture's tag is not drawn under its buttons, and the caption wraps");
  await page.tap("#imgcard > .titlebar .fullbtn"); await page.waitForTimeout(700);
  ok(!(await page.evaluate("document.getElementById('imgcard').classList.contains('full')")), "the round button on the right closes the full view");
  await page.evaluate(() => { for (const e of document.querySelectorAll(".filmstrip.on, .chans.on")) e.classList.remove("on"); });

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
  const menuH = await page.evaluate("document.getElementById('menubar').getBoundingClientRect().bottom"), tabs = await box(page, "#appdock"), ih2 = await page.evaluate("innerHeight");
  const isScreen = r => Math.abs(r.x) < 1 && Math.abs(r.w - vw) < 1 && Math.abs(r.y - menuH) < 2 && Math.abs(r.b - tabs.y) < 2;
  ok(isScreen(sh), "About is a screen: edge to edge, from the menu bar to the tab bar");
  const x = await box(page, "#about > .titlebar .close");
  ok(x.w >= 30 && x.h >= 30 && x.x + x.w <= vw, `its close button is ${Math.round(x.w)} px, on the right`);
  ok(!(await shown(page, "#phcap")) && !(await shown(page, "#phnote")) && !(await shown(page, "#phpill")), "the notes that go with the pictures stay under a screen");
  // the tab bar: five named tabs along the bottom edge, none off the screen
  const tabNames = await page.evaluate(() => [...document.querySelectorAll("#appdock .dk")].filter(b => getComputedStyle(b).display !== "none").map(b => getComputedStyle(b, "::after").content.replace(/"/g, "")));
  ok(tabNames.join(",") === "Cassini,Worlds,Moments,Highlights,Gallery" && await inside(page, "#appdock .dk") && await page.evaluate("(d => d.scrollWidth <= d.clientWidth + 1)(document.getElementById('appdock'))"),
    `the bar at the bottom is five named tabs that fit, with no sideways scrolling (${tabNames.join(", ")})`);
  ok(Math.abs(tabs.x) < 1 && Math.abs(tabs.w - vw) < 1 && Math.abs(tabs.b - ih2) < 1, "the tab bar runs along the bottom edge, the full width");
  // each tab is a screen of its own, with its name and no close button; one at a time
  await tap('#appdock [data-key="app:highlights"]', 900);
  ok(await shown(page, "#hlcard") && !(await shown(page, "#about")), "the Highlights tab opens Highlights and puts About away: one screen at a time");
  sh = await box(page, "#hlcard");
  ok(isScreen(sh) && !(await shown(page, "#hlcard > .titlebar .close")) && /Highlights/.test(await page.textContent("#hlcard > .titlebar")), "Highlights is a screen of its own: edge to edge, its name at the top, no window buttons");
  ok(await inside(page, "#hllist li button, #hllist .hlt, #hllist .hlw"), "no highlight is cut off at the side");
  await tap('#appdock [data-key="app:highlights"]', 700);
  ok(!(await shown(page, "#hlcard")), "the same tab again goes back to the view");
  await tap('#appdock [data-key="app:highlights"]', 900);
  await tap("#hllist li:nth-child(8) button", 2500);
  ok(!(await shown(page, "#hlcard")) && await shown(page, "#hlbar") && await inside(page, "#hlbar, #hlbar *"), "a tap on a highlight plays it: the screen steps aside and a line over the controls says what is playing");
  const bar = await box(page, "#hlbar"), dk2 = await box(page, "#dock");
  ok(bar.b <= dk2.y + 1 && /Dione/.test(await page.textContent("#hlbar .hbt")), "that line sits just over the drawer and names the highlight");
  ok(Math.abs(dk2.b - tabs.y) < 2 && Math.abs(dk2.x) < 1 && Math.abs(dk2.w - vw) < 1, "the drawer sits on the tab bar, the full width");
  await tap("#phgrab", 500);
  ok(!(await shown(page, "#hlbar")), "with the drawer open that line steps aside (the drawer reaches up to the pictures)");
  await tap("#phgrab", 500);
  await tap("#hlbarstop");
  await tap("#play", 300);
  // Worlds: a screen of every body; one tap is that world's view, Cassini brings the mission back
  await tap('#appdock [data-key="app:bodies"]', 900);
  ok(await shown(page, "#dkfolder") && await inside(page, "#dkfolder, #dkfolder button") && isScreen(await box(page, "#dkfolder")) && !(await shown(page, "#dkfolder .fx")), "Worlds is a screen of every body, with no close button");
  await tap('#dkfolder button[data-body="SATURN"]', 2500);
  ok(await page.evaluate("window.cassiniBodyMode && cassiniBodyMode.name") === "SATURN" && !(await shown(page, "#dkfolder")), "a tap on Saturn opens Saturn's view");
  const bm = await box(page, "#bodymenu"), dk3 = await box(page, "#dock"), bmx = await box(page, "#bodymenu > .titlebar .close");
  ok(bm.h < 90 && bm.b <= dk3.y && await inside0(page, "#bodymenu, #bodymenu *") && bmx.w >= 28 && bmx.x + bmx.w <= vw, `the world's bar over the drawer is ${Math.round(bm.h)} px tall, with its close button on the screen`);
  await tap('#appdock [data-key="body:CASSINI"]', 1200);
  ok(!(await page.evaluate("window.cassiniBodyMode && cassiniBodyMode.name")), "the Cassini tab brings the mission back");
  // Moments: a screen with the search and the list; the filters fold behind a button
  await tap('#appdock [data-key="app:moments"]');
  ok(await page.evaluate("!document.getElementById('moments').classList.contains('closed')") && await inside(page, "#moments, #moments button") && isScreen(await box(page, "#moments")) && !(await shown(page, "#moments > .titlebar .close")),
    "the Moments tab opens Moments as a screen of its own, with no window buttons");
  const mq = await box(page, "#mq");
  ok(mq.w > vw * .5 && await page.evaluate("parseFloat(getComputedStyle(document.getElementById('mq')).fontSize)") >= 16 && await shown(page, "#mmore") && !(await shown(page, "#mtypes")), `the search is ${Math.round(mq.w)} px wide in 16 px type, and the filters are behind Filters`);
  const cutDates = await page.evaluate(() => [...document.querySelectorAll("#mlist .d")].filter(d => d.offsetParent && d.scrollWidth > d.clientWidth + 1).length);
  const cutSubs = await page.evaluate(() => [...document.querySelectorAll("#mlist .s")].filter(d => d.offsetParent && d.scrollWidth > d.clientWidth + 1).length);
  ok(cutDates === 0 && cutSubs === 0, "no moment's date or second line is cut off with \"...\"");
  await tap("#mmore", 400);
  const pot = await page.evaluate("(e => e.getBoundingClientRect().height)(document.querySelector('#mbar .mpot span'))");
  ok(await shown(page, "#mtypes") && await inside(page, "#mbar *") && pot < 24, "Filters opens the types, the length and the potential switch, each on the screen (the switch's words on one line)");
  await tap("#mlist li.next button", 800);
  ok(await page.evaluate("document.getElementById('moments').classList.contains('closed')"), "a tap on a moment goes there and back to the view");
  await tap('#appdock [data-key="app:moments"]');
  await tap("#sgear", 300);
  await page.waitForFunction("!document.getElementById('settings').hidden", null, { timeout: 8000 }).catch(() => {});
  ok(await shown(page, "#settings") && await page.evaluate("document.getElementById('moments').classList.contains('closed')") && await inside(page, "#settings nav button") && isScreen(await box(page, "#settings")), "Settings opens as a screen in its place, its sections wrapped onto the screen");
  const hint = await page.evaluate(() => { const r = [...document.querySelectorAll("#settings .srow")].find(r => r.querySelector(".ctl > .seg") && r.querySelector(".hint") && r.offsetParent); return r ? r.querySelector(".hint").getBoundingClientRect().width / r.getBoundingClientRect().width : 0; });
  ok(hint > .9, "a setting with a row of choices puts them under its words, so the hint keeps the full width");
  await tap("#settings > .titlebar .close", 500);
  // Photo Studio (from the menu): its tabs keep their height
  await tap("#menubar .menu.app > button", 400);
  await page.evaluate(() => document.querySelector("#gostudio").scrollIntoView({ block: "center" }));
  await tap("#gostudio", 900);
  const st = await box(page, "#stutabs");
  ok(isScreen(await box(page, "#stucard")) && st.h >= 26 && await inside(page, "#stutabs button"), `the Studio is a screen, and its tabs are ${Math.round(st.h)} px tall (they were squeezed to a sliver)`);
  await tap("#stucard > .titlebar .close", 500);
  // the Copy link note is inside the screen, over the tab bar
  await tap("#menubar .menu.app > button", 400);
  await page.evaluate(() => document.querySelector('[data-act="copylink"]').scrollIntoView({ block: "center" }));
  await tap('[data-act="copylink"]', 500);
  const toast = await box(page, "#linktoast");
  ok(toast.x >= 0 && toast.x + toast.w <= vw && toast.b <= tabs.y, "the Copy link note is inside the screen, over the tab bar");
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
  await page.tap("#imgcard .well"); await page.waitForTimeout(2300);
  ok(await inside0(page, "#imgcard > .titlebar > *, #imgcard .body > *"), "320 px wide: the full view's title bar and caption fit");
  await page.tap("#imgcard > .titlebar .fullbtn"); await page.waitForTimeout(600);
  await page.tap('#appdock [data-key="app:moments"]'); await page.waitForTimeout(600);
  await page.tap("#mmore"); await page.waitForTimeout(400);
  ok(await inside(page, "#moments, #mbar *, #mlist button"), "320 px wide: Moments and its filters fit");
  await page.close();

  // ---- sideways: the pictures down the left edge as before; the same short drawer, tabs and sheets ----
  page = await open(br, "iPhone 13 landscape", "t=2005-10-11T17:30:10&view=follow");
  ok(await roles(page) === "none,none" && !(await shown(page, "#phcap")) && !(await shown(page, "#phnote")), "sideways: the pictures are stacked down the left edge, with no notes");
  ok(await shown(page, "#phgrab") && !(await shown(page, "#prev")) && await shown(page, "#play") && await page.evaluate("!camera.view || !camera.view.enabled"), "sideways: the short drawer, and no shift of the view");
  await page.tap('#appdock [data-key="app:highlights"]'); await page.waitForTimeout(900);
  const lh = await box(page, "#hlcard"), ln = await box(page, "#imgcard");
  ok(lh.x >= ln.x + ln.w && lh.h > 150 && lh.x + lh.w <= await page.evaluate("innerWidth"), `sideways: Highlights is a screen beside the pictures (${Math.round(lh.w)} by ${Math.round(lh.h)} px)`);
  await page.tap("#hllist li:nth-child(8) button"); await page.waitForTimeout(2500);
  const lb = await box(page, "#hlbar");
  ok(lb.x >= ln.x + ln.w, "sideways: the line that says what is playing sits beside the pictures, not on them");
  await page.tap("#hlbarstop"); await page.waitForTimeout(400);
  await page.tap('#appdock [data-key="app:highlights"]'); await page.waitForTimeout(900);
  const lt = await box(page, "#appdock"), lih = await page.evaluate("innerHeight");
  ok(lt.x >= ln.x + ln.w && Math.abs(lt.b - lih) < 1 && lh.b <= lt.y + 1, "sideways: the tab bar is along the bottom, beside the pictures, and the screen ends at it");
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
