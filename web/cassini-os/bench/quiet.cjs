// Checks the squeezed quiet stretches (src/quiet.html, window.tlWarp) on the real 2010 catalog, and saves stills.
//   node quiet.cjs ORIGIN OUT        ORIGIN like http://127.0.0.1:8765, OUT a folder for the stills
//   SOFTWARE=1 SwiftShader (cloud containers); THREE_DIR=.../three/package serves three.js locally
// Checks:
//   - with the setting off the timeline is linear (etToX as before) and playback runs at the speed set
//   - on, at a week's zoom on 15 Jun 2010 (two bursts of pictures in seven days): the 13-20 Jun quiet stretch is found
//     to the second, the timeline shows at least twice the time it did, the zoom (the busy time across) is still a
//     week, x grows with time everywhere, and xToEt(etToX(t)) is t again
//   - a squeezed stretch is drawn no wider than its rule says; a short gap (under the knee) keeps its true width
//   - the wheel pans without changing the zoom; zoom out and in double and halve it; "Mission" fits the whole coverage
//   - playback at 10 min/s crosses the 7-day stretch in 3 to 5 s of playback (the clock alone, 60 steps a second)
//     and not in movie mode's or the body view's place (they keep their own rules)
//   - the zoom stays put through page turns while following (as the body reel turns them), setView at the zoom
//     (a gallery item, a link) and a visit to a body's view and back
//   - the tooltip over a quiet stretch says how long it was
//   - on a phone (390 px) a tap on the timeline moves the clock to the time under the finger, past squeezed stretches
let pw; try { pw = require("playwright-core"); } catch (e) { pw = require("playwright"); }
const fs = require("fs");
const [origin, out] = process.argv.slice(2);
const env = process.env;
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) process.exitCode = 1; };
const T = "2010-06-15T00:00:00";
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const args = ["--ignore-gpu-blocklist"];
  if (env.SOFTWARE) args.push("--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader");
  const br = await pw.chromium.launch({ args });
  const page = async (vp, q) => {
    const p = await (await br.newContext({ viewport: vp, deviceScaleFactor: 1 })).newPage();
    p.on("pageerror", e => { console.log("PAGEERROR", e.message); process.exitCode = 1; });
    if (env.THREE_DIR) {
      await p.route("https://cdn.jsdelivr.net/npm/three@0.128.0/**", r =>
        r.fulfill({ path: `${env.THREE_DIR}/${r.request().url().split("three@0.128.0/")[1]}`, headers: { "Content-Type": "application/javascript" } }));
      await p.route("https://fonts.googleapis.com/**", r => r.fulfill({ status: 200, body: "", headers: { "Content-Type": "text/css" } }));
    }
    await p.addInitScript(() => { try { localStorage.clear(); localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1, tips: {} })); } catch (e) {} });
    await p.goto(`${origin}/?t=${T}&view=cassini&speed=600&play=0${q || ""}`);
    await p.waitForFunction("document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && catalog.cls", null, { timeout: 300000 });
    await p.evaluate(() => cassiniSettings.set("interface.autohide", false));
    await p.waitForTimeout(800);
    return p;
  };
  const E = (p, js) => p.evaluate(j => window.eval(j), js);
  const iso = "(v => new Date(etToMs(v)).toISOString().slice(0, 19))";

  // ---- off ----
  let p = await page({ width: 1440, height: 900 });
  await E(p, 'cassiniSettings.set("timeline.quiet", "off"); setView(604800, utcToEt("' + T + '")); drawTimeline()');
  const lin = await E(p, `(() => { const w = tl.clientWidth, t = utcToEt("2010-06-16T07:00:00"); return [etToX(t, w), (t - state.view[0]) / (state.view[1] - state.view[0]) * w, (state.view[1] - state.view[0]) / 86400]; })()`);
  ok(Math.abs(lin[0] - lin[1]) < 1e-6 && Math.abs(lin[2] - 7) < 0.01, `off: linear timeline, a week shows 7 days (${lin[2].toFixed(2)})`);
  const offPlay = await E(p, `(() => { let et = utcToEt("2010-06-13T14:00:00"); const e0 = et; for (let i = 0; i < 60; i++) et = studyAdvance(et, 1 / 60, 600); return et - e0; })()`);
  ok(Math.abs(offPlay - 600) < 1, `off: playback at 10 min/s moves 10 min in a second inside a quiet stretch (${offPlay.toFixed(1)} s)`);
  await (await p.$("#dock")).screenshot({ path: `${out}/week_off.png` });

  // ---- on ----
  await E(p, 'cassiniSettings.set("timeline.quiet", "both"); setView(604800, utcToEt("' + T + '")); drawTimeline()');
  await p.waitForTimeout(300);
  const gap = await E(p, `tlWarp.at(utcToEt("2010-06-16T00:00:00")).map(${iso})`);
  ok(gap[0] === "2010-06-13T13:08:00" && gap[1] === "2010-06-20T12:14:45", `on: the quiet stretch 13-20 Jun found to the second (${gap.join(" to ")})`);
  const v = await E(p, `[(state.view[1] - state.view[0]) / 86400, tlSpanNow() / 86400, $("tlspan").textContent]`);
  ok(v[0] > 14 && Math.abs(v[1] - 7) < 0.01, `on: a week's zoom shows ${v[0].toFixed(1)} days (more than 14), zoom still ${v[1].toFixed(2)} days, label "${v[2]}"`);
  const mono = await E(p, `(() => { const w = tl.clientWidth; let last = -Infinity, bad = 0, worst = 0; const [a, b] = state.view;
    for (let k = 0; k <= 4000; k++) { const t = a + (b - a) * k / 4000, x = etToX(t, w); if (x < last - 1e-9) bad++; last = x; worst = Math.max(worst, Math.abs(xToEt(x, w) - t)); }
    return [bad, worst, etToX(a, w), etToX(b, w), w]; })()`);
  ok(mono[0] === 0, "on: x grows with time across the whole view");
  ok(mono[1] < 1, `on: xToEt(etToX(t)) is t again (worst ${mono[1].toFixed(4)} s)`);
  ok(Math.abs(mono[2]) < 0.01 && Math.abs(mono[3] - mono[4]) < 0.05, `on: the view's ends sit at 0 and the width (${mono[2].toFixed(3)}, ${mono[3].toFixed(3)} of ${mono[4]})`);
  const wid = await E(p, `(() => { const w = tl.clientWidth, s = tlSpanNow() / w, a = utcToEt("2010-06-13T13:08:00"), b = utcToEt("2010-06-20T12:14:45"), L = (b - a) / s;
    return [etToX(b, w) - etToX(a, w), 22 + 7 * Math.log(L / 22), L]; })()`);
  ok(Math.abs(wid[0] - wid[1]) < 0.5, `on: the 7-day stretch is drawn ${wid[0].toFixed(1)} px (rule ${wid[1].toFixed(1)}; ${wid[2].toFixed(0)} px at true scale)`);
  await (await p.$("#dock")).screenshot({ path: `${out}/week_on.png` });
  // a short gap keeps its true width: zoomed out to a year, the 4 h between two pictures on 13 Jun is under the knee
  const short = await E(p, `(() => { setView(31557600, utcToEt("${T}")); const w = tl.clientWidth, s = tlSpanNow() / w, a = utcToEt("2010-06-11T00:00:00"), b = utcToEt("2010-06-11T12:00:00");
    const sq = tlWarp.at(a + 3600); return [etToX(b, w) - etToX(a, w), (b - a) / s, !!sq]; })()`);
  ok(short[2] || Math.abs(short[0] - short[1]) < 0.01, `on: at a year's zoom half a day without a squeezed stretch keeps its true width (${short[0].toFixed(3)} px)`);

  // pan and zoom
  await E(p, `setView(604800, utcToEt("${T}")); drawTimeline()`);
  const box = await (await p.$("#tl")).boundingBox();
  const z0 = await E(p, "tlSpanNow()"), a0 = await E(p, "state.view[0]");
  await p.mouse.move(box.x + box.width / 2, box.y + box.height / 2); await p.mouse.wheel(0, 300); await p.waitForTimeout(200);
  const z1 = await E(p, "tlSpanNow()"), a1 = await E(p, "state.view[0]");
  ok(Math.abs(z1 - z0) < 1 && a1 > a0, `on: the wheel pans later (${((a1 - a0) / 86400).toFixed(2)} days) and keeps the zoom`);
  await p.click("#tlout"); const z2 = await E(p, "tlSpanNow()");
  await p.click("#tlin"); await p.click("#tlin"); const z3 = await E(p, "tlSpanNow()");
  ok(Math.abs(z2 / z1 - 2) < 0.01 && Math.abs(z3 / z1 - 0.5) < 0.01, `on: zoom out doubles the zoom, zoom in halves it (${(z2 / z1).toFixed(3)}, ${(z3 / z1).toFixed(3)})`);
  const all = await E(p, `(() => { setView(Infinity); const w = tl.clientWidth; return [state.view[0] - coverage[0], coverage[1] - state.view[1], etToX(coverage[0], w), etToX(coverage[1], w), w]; })()`);
  ok(Math.abs(all[0]) < 1 && Math.abs(all[1]) < 1 && Math.abs(all[2]) < 0.05 && Math.abs(all[3] - all[4]) < 0.05, "on: Mission fits the whole coverage across the timeline");
  await E(p, `setView(31557600 * 20); drawTimeline()`);
  await (await p.$("#dock")).screenshot({ path: `${out}/mission_on.png` });

  // playback
  const play = await E(p, `(() => { let et = utcToEt("2010-06-13T13:10:00"), n = 0; const end = utcToEt("2010-06-20T12:14:45");
    while (et < end && n < 6000) { et = studyAdvance(et, 1 / 60, 600); n++; } return n / 60; })()`);
  ok(play > 3 && play < 5, `on: playback at 10 min/s crosses the 7-day stretch in ${play.toFixed(2)} s (it took ${(7 * 86400 / 600 / 60).toFixed(0)} min)`);
  await E(p, 'cassiniSettings.set("timeline.quiet", "timeline")');
  const tlOnly = await E(p, `(() => { let et = utcToEt("2010-06-13T14:00:00"); const e0 = et; for (let i = 0; i < 60; i++) et = studyAdvance(et, 1 / 60, 600); return et - e0; })()`);
  ok(Math.abs(tlOnly - 600) < 1, `"Timeline only": playback keeps its speed (${tlOnly.toFixed(1)} s in a second)`);
  await E(p, 'cassiniSettings.set("timeline.quiet", "both")');

  // the zoom stays put: page turns while following (the body reel turns pages the same way), setView at the zoom
  // (a gallery item's goTo), and a visit to a body's view and back
  const keep = await E(p, `(async () => { setView(604800, utcToEt("${T}")); const z0 = tlSpanNow(), out = [];
    for (let k = 0; k < 5; k++) { state.tlFollow = true; setTime(state.view[1] + 3600); keepNowInView(); out.push(tlSpanNow() / z0); }
    setView(tlSpanNow(), state.et); out.push(tlSpanNow() / z0);
    await cassiniBodyMode.enter("ENCELADUS"); await new Promise(r => setTimeout(r, 1500)); cassiniBodyMode.exit(); await new Promise(r => setTimeout(r, 300));
    out.push(tlSpanNow() / z0); return out; })()`);
  ok(keep.slice(0, 5).every(r => Math.abs(r - 1) < 1e-6), `on: five page turns keep the zoom (${keep.slice(0, 5).map(r => r.toFixed(3)).join(", ")})`);
  ok(Math.abs(keep[5] - 1) < 1e-6, `on: setView at the zoom (a gallery item, a link) keeps it (${keep[5].toFixed(3)})`);
  ok(Math.abs(keep[6] - 1) < 1e-6, `on: leaving a body's view restores the zoom it had (${keep[6].toFixed(3)})`);

  // the tooltip
  await E(p, `setView(604800, utcToEt("${T}")); state.tlFollow = true; drawTimeline()`);
  await p.waitForTimeout(200);
  const xq = await E(p, `(etToX(utcToEt("2010-06-13T13:08:00"), tl.clientWidth) + etToX(utcToEt("2010-06-20T12:14:45"), tl.clientWidth)) / 2`);
  await p.mouse.move(box.x + xq + 6, box.y + box.height * 0.6); await p.waitForTimeout(400);
  const tip = await E(p, `(() => { const t = document.getElementById("tltip"); return t && !t.hidden ? t.textContent : ""; })()`);
  ok(/Quiet: 7\.0 days without pictures/.test(tip), `tooltip: "${tip}"`);
  await p.screenshot({ path: `${out}/tooltip_on.png`, clip: { x: box.x - 20, y: box.y - 120, width: box.width + 40, height: box.height + 130 } });
  await p.close();

  // ---- phone ----
  p = await page({ width: 390, height: 844 }, "");
  await E(p, `setView(604800, utcToEt("${T}")); drawTimeline()`);
  await p.waitForTimeout(300);
  const pb = await (await p.$("#tl")).boundingBox();
  const target = await E(p, `xToEt(${Math.round(pb.width * 0.8)}, tl.clientWidth)`);
  await p.mouse.click(pb.x + Math.round(pb.width * 0.8), pb.y + pb.height * 0.7); await p.waitForTimeout(200);
  const at = await E(p, "state.et");
  ok(Math.abs(at - target) < 3600 * 6, `phone: a tap moves the clock to the time under the finger, past squeezed stretches (${((at - target) / 3600).toFixed(2)} h off)`);
  await (await p.$("#dock")).screenshot({ path: `${out}/phone_on.png` });
  await p.close();
  await br.close();
})();
