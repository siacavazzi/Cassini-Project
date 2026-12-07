// The simpler desktop (2026-12): a dock of nine named icons with a Tools list and All worlds; six menus that each mean
// one thing (no Highlights menu, no gear in the menu bar); Highlights, Flybys and Everything as tabs of Moments with
// the filters behind one button; the timeline on the dock as one shelf, the speed in words between a minus and a plus,
// a Movie mode switch and one speaker; one mode pill in the menu bar with the way out; Settings in five sections plus
// Advanced, with search; plain names.
// Run: node web/test_simple_desktop.cjs http://127.0.0.1:PORT [THREE_DIR]
// (the port serving Cassini OS with replay data, a frame server or a fake one; THREE_DIR an `npm pack three@0.128.0`
// unpacked, for when the CDN is blocked)
const { chromium } = require("playwright");
const [base, three] = process.argv.slice(2);
let failed = 0;
const ok = (c, msg) => { console.log((c ? "ok   " : "FAIL ") + msg); if (!c) failed++; };
async function open(br, q, size) {
  const ctx = await br.newContext({ viewport: size || { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  page.on("pageerror", e => { ok(false, "page error: " + e.message.slice(0, 160)); });
  if (three) await page.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await page.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await page.addInitScript(() => { if (sessionStorage.getItem("t")) return; sessionStorage.setItem("t", "1"); localStorage.clear(); localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", '{"tour":1,"tips":{}}'); });
  await page.goto(`${base}/${q}`);
  await page.waitForFunction("document.getElementById('loading') ? document.getElementById('loading').hidden : true", null, { timeout: 180000 });
  await page.evaluate("cassiniSettings.set('interface.autohide', false)");
  await page.waitForTimeout(1500);
  return [ctx, page];
}
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  let [ctx, page] = await open(br, "?t=2017-01-16T11:53:09&play=0&tour=0");
  const text = sel => page.evaluate(s => [...document.querySelectorAll(s)].map(e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join("").trim()), sel);
  const menu = async name => { await page.keyboard.press("Escape"); await page.mouse.move(700, 450); await page.click(`#menubar > .menu > button:text-is("${name}")`); await page.waitForTimeout(150); };

  // ---- the dock ----
  const dock = await page.evaluate(() => [...document.querySelectorAll("#appdock .dk:not(.mini)")].map(b => b.dataset.short));
  ok(dock.join() === "Cassini,Saturn,Titan,Enceladus,All worlds,Moments,Gallery,Tools,Settings", `the dock holds nine named icons (${dock.join(", ")})`);
  ok(await page.evaluate(() => [...document.querySelectorAll("#appdock .dk")].every(b => { const s = getComputedStyle(b, "::after"); return s.content.includes(b.dataset.short) && +s.opacity === 1; })), "every icon's name shows under it without a hover");
  await page.click('#appdock [data-key="app:tools"]'); await page.waitForTimeout(200);
  const tools = await page.evaluate(() => [...document.querySelectorAll("#dktools button")].map(b => b.textContent));
  ok(["Gallery", "Movie Editor", "Save a Movie", "Photo Studio", "Movie Mode", "Screensaver"].every(t => tools.includes(t)), `Tools lists the apps and the two modes (${tools.join(", ")})`);
  await page.click('#dktools button:text-is("Movie Editor")'); await page.waitForTimeout(600);
  ok(await page.evaluate("document.getElementById('dktools').hidden && !document.getElementById('mecard').hidden"), "a Tools entry opens its app");
  await page.evaluate("document.querySelector('#mecard .close').click()"); await page.waitForTimeout(300);
  await page.click('#appdock [data-key="app:bodies"]'); await page.waitForTimeout(800);
  ok(await page.evaluate("!document.getElementById('dkfolder').hidden && document.querySelectorAll('#dkfolder button[data-body]').length > 20"), "All worlds opens the folder of every world");
  await page.click('#dkfolder button[data-body="MIMAS"]'); await page.waitForTimeout(2500);
  ok(await page.evaluate("cassiniBodyMode.name === 'MIMAS' && !!document.querySelector('#appdock [data-key=\"body:MIMAS\"]')"), "a world picked there opens its view and joins the row while it is open");

  // ---- the mode pill ----
  let pill = await page.evaluate(() => ({ hidden: document.getElementById("modepill").hidden, k: document.querySelector("#modepill .mk").textContent, x: document.querySelector("#modepill .mx").textContent }));
  ok(!pill.hidden && pill.k === "Mimas only" && /Back to the whole mission/.test(pill.x), `a world's view is named in the menu bar with its way out (${pill.k} · ${pill.x})`);
  ok((await text("#imgcard .titlebar"))[0] === "Mimas · Narrow-angle Camera", "its camera windows are named in whole words");
  await page.click("#modepill .mx"); await page.waitForTimeout(1500);
  ok(await page.evaluate("!cassiniBodyMode.name && document.getElementById('modepill').hidden"), "the pill's button goes back to the whole mission, and no pill means no mode");
  await page.evaluate("cassiniDock.go('CASSINI')"); await page.waitForTimeout(700);
  ok(await page.evaluate("!document.querySelector('#appdock [data-key=\"body:MIMAS\"]')"), "the extra world leaves the row once the view has left it");
  await page.click("#movie"); await page.waitForFunction(() => document.querySelector("#modepill .mk").textContent === "Movie mode", null, { timeout: 5000 }).catch(() => {}); await page.waitForTimeout(300);
  pill = await page.evaluate(() => ({ k: document.querySelector("#modepill .mk").textContent, d: document.querySelector("#modepill .md").textContent, v: document.getElementById("speedv").textContent, sw: document.getElementById("movie").getAttribute("aria-pressed") }));
  ok(pill.k === "Movie mode" && /pictures only, 5 a second/.test(pill.d) && pill.v === "5 pictures a second" && pill.sw === "true", `movie mode: the switch is on, the pill and the speed say so (${pill.d}; ${pill.v})`);
  await page.click("#modepill .mx"); await page.waitForTimeout(300);
  ok(await page.evaluate("!cassiniMovie.on && document.getElementById('modepill').hidden"), "Leave on the pill leaves movie mode");

  // ---- the menus ----
  const titles = await text("#menubar > .menu > button");
  ok(titles.join() === "Cassini OS,Go,Tools,View,Window,Help", `six menus (${titles.join(", ")})`);
  ok(await page.evaluate("!document.getElementById('hlmenu') && getComputedStyle(document.getElementById('sgear')).display === 'none'"), "no Highlights menu and no gear in the menu bar");
  const go = await text("#gomenu button");
  ok(go.join() === "Next Moment,Previous Moment,Go to a Date…,Cassini,Saturn,Titan,Enceladus,All Worlds…,Copy Link to This Moment", "Go is only for going places");
  const tm = await text("#toolsmenu button");
  ok(tm.slice(0, 4).join() === "Gallery…,Movie Editor…,Save a Movie…,Photo Studio…" && tm.slice(-2).join() === "Movie Mode,Screensaver", `Tools holds the apps, then the modes (${tm.join(", ")})`);
  ok((await text("#helpmenu button")).join() === "Welcome,Take the Tour,Keyboard Shortcuts,How the Pictures Are Made", "Help holds the welcome, the tour, the keys and how the pictures are made");
  await menu("Go"); await page.click('#gomenu [data-act="godate"]'); await page.waitForTimeout(300);
  ok(await page.evaluate("!document.getElementById('godate').hidden"), "Go to a Date opens its card");
  await page.fill("#gdday", "2005-01-14"); await page.click("#gdgo"); await page.waitForTimeout(600);
  ok(await page.evaluate("new Date(etToMs(state.et)).toISOString().slice(0, 16) === '2005-01-14T12:00' && !state.playing && document.getElementById('godate').hidden"), "a date takes the clock there, paused");
  await page.keyboard.press("d"); await page.waitForTimeout(200);
  ok(await page.evaluate("!document.getElementById('godate').hidden"), "D opens it too");
  await page.fill("#gdday", "2030-01-01"); await page.click("#gdgo"); await page.waitForTimeout(200);
  ok(await page.evaluate("!document.getElementById('godate').hidden && document.getElementById('gdnote').classList.contains('bad')"), "a date outside the mission says so and goes nowhere");
  await page.keyboard.press("Escape");
  await menu("Go"); await page.click('#gomenu [data-act="worlds"]'); await page.waitForTimeout(700);
  ok(await page.evaluate("!document.getElementById('dkfolder').hidden"), "Go > All Worlds opens the same folder");
  await page.keyboard.press("Escape");
  await menu("Help"); await page.click('#helpmenu [data-act="keys"]'); await page.waitForTimeout(300);
  ok(await page.evaluate("!document.getElementById('deskkeys').hidden && document.querySelectorAll('#deskkeys dt').length > 10"), "Keyboard Shortcuts lists the keys");
  await page.keyboard.press("Escape");
  // Tidy Up Windows
  await page.evaluate(() => { const w = document.getElementById("imgcard"); Object.assign(w.style, { left: "500px", top: "300px", right: "auto", width: "300px" }); cassiniWM.minimize(document.getElementById("wacard")); });
  await page.waitForTimeout(600);
  await menu("Window"); await page.click('[data-act="tidy"]'); await page.waitForTimeout(800);
  ok(await page.evaluate(() => { const n = document.getElementById("imgcard"), w = document.getElementById("wacard"); return !n.style.left && !n.style.width && n.getBoundingClientRect().left < 40 && !w.hidden && !w.dataset.min; }), "Tidy Up Windows puts the camera windows back in their places");

  // ---- the shelf and the plain controls ----
  const sh = await page.evaluate(() => { const t = document.getElementById("dock").getBoundingClientRect(), d = document.getElementById("appdock").getBoundingClientRect();
    return { shelf: document.body.classList.contains("shelf"), bar: getComputedStyle(document.querySelector("#dock .titlebar")).display, gap: Math.round(d.top - t.bottom), dw: Math.round(d.width - t.width), dl: Math.round(d.left - t.left) }; });
  ok(sh.shelf && sh.bar === "none" && Math.abs(sh.gap) <= 2 && Math.abs(sh.dw) <= 2 && Math.abs(sh.dl) <= 2, `the timeline has no title bar and sits on the dock as one shelf (gap ${sh.gap}px, width off by ${sh.dw}px)`);
  ok(await page.evaluate("getComputedStyle(document.querySelector('#menubar li:has(> [data-win=\"dock\"])')).display === 'none'"), "the Window menu does not offer to hide it");
  await page.evaluate("setSpeed(600)"); await page.waitForTimeout(400);
  const sp = async () => page.evaluate("document.getElementById('speedv').textContent");
  ok(await sp() === "10 minutes per second", `the speed reads in words (${await sp()})`);
  await page.click("#spup"); await page.waitForTimeout(400);
  ok(await sp() === "1 hour per second", `plus goes one step faster (${await sp()})`);
  await page.click("#spdown"); await page.click("#spdown"); await page.waitForTimeout(400);
  ok(await sp() === "1 minute per second", `minus goes slower (${await sp()})`);
  ok(await page.evaluate("getComputedStyle(document.getElementById('speed')).display === 'none' && getComputedStyle(document.getElementById('warp')).display === 'none'"), "no slider and no row of arrows beside it");
  ok(await page.evaluate("!document.getElementById('mute') && !!document.getElementById('ssound')"), "one speaker, in the menu bar");
  ok(await page.evaluate("!/min\\/s|h\\/s/.test(document.getElementById('mday').textContent)"), "the line under the clock does not repeat the speed");
  ok(await page.evaluate("getComputedStyle(document.getElementById('tlnow')).visibility === 'hidden'"), "Back to now is out of sight while the timeline follows the clock");
  await page.evaluate("state.tlFollow = false"); await page.waitForTimeout(400);
  ok(await page.evaluate("getComputedStyle(document.getElementById('tlnow')).visibility === 'visible'"), "and shows once the timeline has been scrolled away");
  await page.evaluate("document.getElementById('tlnow').click(); cassiniSettings.set('playback.speedControl', 'both')"); await page.waitForTimeout(300);
  ok(await page.evaluate("getComputedStyle(document.getElementById('speed')).display !== 'none' && getComputedStyle(document.getElementById('spup')).display === 'none'"), "Settings still offers the slider and the arrows");
  await page.evaluate("cassiniSettings.set('playback.speedControl', 'plain'); cassiniSettings.set('interface.dockPosition', 'left')"); await page.waitForTimeout(500);
  ok(await page.evaluate("!document.body.classList.contains('shelf') && getComputedStyle(document.querySelector('#dock .titlebar')).display !== 'none'"), "with the dock on a side the timeline is a window again");
  await page.evaluate("cassiniSettings.set('interface.dockPosition', 'bottom')"); await page.waitForTimeout(400);

  // ---- Moments ----
  await page.click('#appdock [data-key="app:moments"]'); await page.waitForTimeout(900);
  const tabs = await text("#mtabs button");
  ok(tabs.join() === "Highlights,Flybys,Everything" && await page.evaluate("cassiniMoments.tab === 'hl' && document.querySelectorAll('#hllist li').length > 5"), "Moments opens on Highlights, with Flybys and Everything beside it");
  ok(await page.evaluate("document.querySelectorAll('#appdock .dk.mini').length === 0"), "Moments has one icon in the dock, not two");
  ok(await page.evaluate("![...document.querySelectorAll('#hllist .hlm')].some(e => /NAC|WAC/.test(e.textContent))"), "a highlight's line has no camera codes");
  await page.click('#mtabs [data-tab="fly"]'); await page.waitForTimeout(400);
  ok(await page.evaluate(() => { const t = new Set([...document.querySelectorAll("#mlist li[data-type]")].map(li => li.dataset.type)); return t.size === 1 && t.has("flyby") && getComputedStyle(document.getElementById("mmore")).display === "none"; }), "Flybys shows the flybys alone");
  await page.click('#mtabs [data-tab="all"]'); await page.waitForTimeout(400);
  ok(await page.evaluate("new Set([...document.querySelectorAll('#mlist li[data-type]')].map(li => li.dataset.type)).size > 3 && getComputedStyle(document.getElementById('mtypes').parentElement).display === 'none' && getComputedStyle(document.getElementById('msort').parentElement).display === 'none'"), "Everything shows the whole list, with the sort and filters out of sight");
  await page.click("#mmore"); await page.waitForTimeout(200);
  ok(await page.evaluate("getComputedStyle(document.getElementById('mtypes').parentElement).display !== 'none' && /Include unconfirmed finds/.test(document.getElementById('mbar').textContent)"), "Filters brings them out, in plain words");
  await page.evaluate("cassiniDock.go('TITAN')"); await page.waitForTimeout(2500);
  ok(await page.evaluate("cassiniMoments.tab !== 'hl' && document.querySelector('#mtabs [data-tab=\"hl\"]').hidden"), "a world's view has no Highlights tab");
  await page.evaluate("cassiniBodyMode.exit()"); await page.waitForTimeout(1200);

  // ---- Settings ----
  await page.click('#appdock [data-key="app:settings"]'); await page.waitForTimeout(400);
  const nav = await page.evaluate(() => [...document.querySelectorAll("#snav > *")].map(e => (e.className === "adv" ? "|" : "") + e.textContent));
  ok(nav.slice(0, 5).join() === "General,Pictures,Playback,Space view,Sound" && nav[5] === "|Advanced" && nav.length === 9, `Settings: five sections, then Advanced (${nav.join(", ")})`);
  // every setting is still reachable in some section
  const reach = await page.evaluate(async () => {
    const seen = new Set();
    for (const s of [...document.querySelectorAll("#snav button")].map(b => b.dataset.s)) {
      document.querySelector(`#snav button[data-s="${s}"]`).click(); await new Promise(r => setTimeout(r, 30));
      document.querySelectorAll("#spane .srow").forEach(r => seen.add(r.dataset.key));
    }
    const all = cassiniSettings.defined.filter(d => !d.hidden).map(d => d.key);
    return { all: all.length, missing: all.filter(k => !seen.has(k)) };
  });
  ok(reach.all > 50 && !reach.missing.length, `all ${reach.all} settings are in one of the sections${reach.missing.length ? " (missing " + reach.missing.join(", ") + ")" : ""}`);
  await page.fill("#sq", "fade after"); await page.waitForTimeout(300);
  ok(await page.evaluate("document.querySelectorAll('#spane .srow').length >= 1 && !!document.querySelector('#spane .srow[data-key=\"interface.idleDelay\"]')"), "search finds a setting by its name, whatever section it is in");
  await page.fill("#sq", "zzzz"); await page.waitForTimeout(500);
  ok(await page.evaluate("!!document.querySelector('#spane .snone')"), "and says when nothing matches");
  await page.evaluate("cassiniSettings.close()");

  // ---- plain names ----
  const lv = await text("#imgcard .levels button");
  ok(lv.join() === "As sent,Cleaned,Color,Finished", `the picture styles read ${lv.join(", ")}`);
  const page2 = await page.evaluate(() => document.getElementById("app").innerText);
  for (const old of ["Neon HUD", "Cassini Studio", "Ambient Mode", "Export Movie", "Cassini Replay", "All bodies", "Imaging now", "Last frame"]) ok(!page2.includes(old), `"${old}" is gone from the screen`);
  await ctx.close();

  // ---- a phone keeps its own layout: no shelf, no pill, the timeline's controls still fit ----
  [ctx, page] = await open(br, "?t=2017-01-16T11:53:09&play=0&tour=0", { width: 390, height: 664 });
  const ph = await page.evaluate(() => ({ phone: document.body.classList.contains("phone"), shelf: document.body.classList.contains("shelf"), sw: document.documentElement.scrollWidth,
    head: document.querySelector(".lcdhead").scrollWidth - document.querySelector(".lcdhead").clientWidth, sp: document.getElementById("speedv").textContent }));
  ok(ph.phone && !ph.shelf && ph.sw <= 390, "on a phone there is no shelf and the page does not scroll sideways");
  ok(ph.head <= 1, `the timeline's controls fit a phone (${ph.head}px over; speed reads "${ph.sp}")`);
  await ctx.close();
  await br.close();
  console.log(failed ? `${failed} failed` : "all passed");
  process.exit(failed ? 1 : 0);
})();
