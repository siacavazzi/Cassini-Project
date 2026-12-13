// The Export window when the highlighted stretch changes (UI audit 2026-12-11):
//   1. a camera picked by hand for one stretch, then a stretch that camera took no picture in: Export said "No
//      pictures in this stretch." and stayed off, over a stretch with the other camera's pictures
//   2. a camera picked by hand on a stretch it took no picture in stays as picked (no flip back)
//   3. a finished film stayed under the plan of the next stretch, with its Download, Add to Gallery and Copy link
//      (skipped where this browser cannot make a film)
// Run: node web/test_export_stretch_change.cjs PORT THREE_DIR   (as web/test_ui_state_bugs.cjs)
// BOTH, WAC (and their ends) can be set in the environment as "from,until" in UTC: a stretch with both cameras'
// pictures, and one with the wide-angle camera's alone
const { chromium } = require("playwright");
const [port, three] = process.argv.slice(2);
const BOTH = (process.env.BOTH || "2005-06-21 06:00:00,2005-06-21 09:00:00").split(","), WAC = (process.env.WAC || "2005-06-01 04:45:00,2005-06-01 05:40:00").split(",");
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) process.exitCode = 1; };
(async () => {
  const br = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const ctx = await br.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage(); const errors = [];
  p.on("pageerror", e => { console.log("PAGEERROR", e.message); errors.push(e.message); });
  if (three) await p.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r => r.fulfill({ path: `${three}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
  await p.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
  await p.addInitScript(() => { try { localStorage.clear(); localStorage.setItem("cassini-os-settings-v1", JSON.stringify({ "interface.autohide": false, "interface.tips": false })); localStorage.setItem("cassini-os-welcomed", "1"); } catch (e) {} });
  await p.goto(`http://127.0.0.1:${port}/?t=2005-06-21T07:15:00&view=follow&speed=600&play=0`);
  await p.waitForFunction("document.getElementById('loading').hidden", null, { timeout: 240000 });
  await p.waitForTimeout(2500);
  await p.evaluate(() => cassiniExport.open());
  // highlight a stretch through the window's own From and Until, and wait for its plan
  const stretch = async ([from, until]) => {
    await p.evaluate(([from, until]) => {
      cassiniExport.clear(true);
      for (const [id, v] of [["exfrom", from], ["exuntil", until]]) { const el = document.getElementById(id); el.value = v; el.dispatchEvent(new Event("change", { bubbles: true })); }
    }, [from, until]);
    await p.waitForFunction(() => { const t = document.getElementById("exsum").textContent; return t && !/Counting|Mark the other/.test(t); }, null, { timeout: 60000 });
    await p.waitForTimeout(1500);
    return p.evaluate(() => ({ cams: cassiniExport.state.cams, sum: document.getElementById("exsum").textContent.slice(0, 60), off: document.getElementById("exgo").disabled, done: !document.getElementById("exdone").hidden }));
  };
  const pick = async v => { await p.click(`#excams button[data-v="${v}"]`); await p.waitForTimeout(2500); return p.evaluate(() => ({ cams: cassiniExport.state.cams, sum: document.getElementById("exsum").textContent.slice(0, 60), off: document.getElementById("exgo").disabled })); };

  let r = await stretch(BOTH);
  ok(r.cams === "NW" && !r.off, `a stretch with both cameras' pictures is planned with Both (${r.cams}: ${r.sum})`);
  r = await pick("N");
  ok(r.cams === "N" && !r.off, `NAC picked by hand there (${r.sum})`);

  // ---- 1. the next stretch has the wide-angle camera's pictures alone ----
  r = await stretch(WAC);
  ok(r.cams === "W" && !r.off && !/No pictures/.test(r.sum), `on a stretch with WAC pictures alone, Export plans them and can be pressed (${r.cams}, Export ${r.off ? "off" : "on"}: ${r.sum})`);

  // ---- 2. picked by hand on the stretch itself: as picked ----
  r = await pick("N");
  await p.waitForTimeout(3000);
  const later = await p.evaluate(() => cassiniExport.state.cams);
  ok(r.cams === "N" && later === "N" && /No pictures/.test(r.sum) && r.off, `NAC picked by hand on that stretch stays NAC, with no pictures (${r.cams}, ${later}: ${r.sum})`);

  // ---- 3. a finished film is put away when another stretch is highlighted ----
  await pick("W");
  await p.click("#exgo");
  const made = await p.waitForFunction(() => !document.getElementById("exdone").hidden, null, { timeout: 90000 }).then(() => true, () => false);
  if (!made) console.log("SKIP no film was made here (" + (await p.evaluate(() => document.getElementById("exstate").textContent)) + "): the finished-film check needs a browser that can encode video");
  else {
    const name = await p.evaluate(() => document.getElementById("exdl").getAttribute("download"));
    await p.click("#excap"); await p.waitForTimeout(1500);
    ok(await p.evaluate(() => !document.getElementById("exdone").hidden), `the film (${name}) stays shown when only an option changes`);
    r = await stretch(BOTH);
    ok(!r.done, `the film of the earlier stretch is put away when another stretch is highlighted (shown: ${r.done}; state "${await p.evaluate(() => document.getElementById("exstate").textContent)}")`);
    ok(!r.off, `Export can be pressed for the new stretch (${r.sum})`);
  }
  ok(!errors.length, `no page errors (${errors.length})`);
  await br.close();
})().catch(e => { console.error(e); process.exit(1); });
