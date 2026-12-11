// A film made while the page's own frame catalog (the clock's months) is still on its way, or never came: the film is
// made, the same as one made with it loaded. Making a movie pass's frames here asks steady-local.html for the frame's
// pass (window.cassiniPassOfId, head-quiet.html kOf), which read the catalog that was not there: "Cannot read
// properties of null (reading 'kOf')" and "The film could not be made" (Sam 12-11, the hype films: F ring
// 2009-04-24 and 2008-10-06, spokes 2007-02-01, a Rhea flyby, on a busy staging server).
// The test holds back the clock's months (2005-04..08) while it exports a stretch of 2009 (F ring, ISS_109RF_FRSTRCHAN001,
// 207 pictures), then exports it again with the catalog loaded, and compares the two films frame by frame.
// Run: node web/test_export_before_catalog.cjs http://localhost:PORT OUT   (ffmpeg on the PATH)
// (a secure context, so the browser has a video encoder: the public site from build.py --public, served on localhost)
const { chromium } = require("playwright");
const fs = require("fs");
const [base, out, A = "293839346.2", B = "293878464.9", CAM = "N"] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const check = (ok, what) => { console.log(ok ? "ok" : "FAIL", what); if (!ok) process.exitCode = 1; };

async function film(held) {
  const br = await chromium.launch({ channel: "chrome", headless: true, args: ["--disable-background-timer-throttling", "--disable-renderer-backgrounding"] });
  const page = await (await br.newContext({ viewport: { width: 1600, height: 1000 } })).newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  // (the clock's months held back for longer than the film takes)
  if (held) await page.route(/\/data\/months\/2005-0[4-8]\.json/, async r => { await new Promise(z => setTimeout(z, 600000)); await r.continue().catch(() => {}); });
  await page.goto(`${base}/?t=2005-06-15T00:00:00&play=0`, { waitUntil: "load", timeout: 180000 });
  await page.waitForFunction(() => window.cassiniExport && window.cassiniSettings && window.cassiniPlanLocal, null, { timeout: 180000 });
  if (!held) await page.waitForFunction(() => typeof catalog !== "undefined" && !!catalog, null, { timeout: 180000 });
  await page.waitForTimeout(3000);
  const r = await page.evaluate(async ([a, b, cams]) => {
    const S = window.cassiniSettings, E = window.cassiniExport, sl = ms => new Promise(z => setTimeout(z, ms));
    S.set("export.adaptive", false); S.set("export.fps", 10); S.set("export.caption", false); S.set("export.sound", false);
    E.open(); E.mark(+a, +b); await sl(300);
    const btn = document.querySelector(`#excams button[data-v="${cams}"]`); if (btn) btn.click();
    for (let i = 0; i < 1200 && document.getElementById("exgo").disabled; i++) await sl(100);
    const info = { catalog: typeof catalog !== "undefined" && !!catalog, sum: document.getElementById("exsum").textContent };
    document.getElementById("exgo").click();
    for (let i = 0; i < 6000 && !E.state.made && !/Failed|could not|cannot/i.test(document.getElementById("exstate").textContent); i++) await sl(100);
    info.state = document.getElementById("exstate").textContent;
    if (E.state.made) {
      const buf = new Uint8Array(await (await (await fetch(document.getElementById("exvid").src)).blob()).arrayBuffer());
      let s = ""; for (let i = 0; i < buf.length; i += 32768) s += String.fromCharCode.apply(null, buf.subarray(i, i + 32768));
      info.mp4 = btoa(s);
    }
    return info;
  }, [A, B, CAM]);
  await br.close();
  const mp4 = r.mp4 ? Buffer.from(r.mp4, "base64") : null;
  if (mp4) fs.writeFileSync(`${out}/${held ? "catalog-held" : "catalog-loaded"}.mp4`, mp4);
  return { ...r, mp4, errors };
}

(async () => {
  const held = await film(true);
  console.log("catalog held back:", held.sum, "|", held.state, held.errors.length ? `| page errors: ${held.errors.join("; ")}` : "");
  check(!held.catalog, "the clock's months had not come when the film was made");
  check(!held.errors.some(e => /kOf/.test(e)), "no page error reading the catalog that is not there");
  check(!!held.mp4, "the film is made with the catalog held back");
  const loaded = await film(false);
  console.log("catalog loaded:", loaded.sum, "|", loaded.state);
  check(!!loaded.mp4, "the film is made with the catalog loaded");
  if (held.mp4 && loaded.mp4) {
    // (decoded frame by frame, ffmpeg's framemd5: the files differ in the time they were written)
    const frames = f => require("child_process").execFileSync("ffmpeg", ["-v", "error", "-i", f, "-f", "framemd5", "-"]).toString()
      .split("\n").filter(l => l && !l.startsWith("#")).map(l => l.split(",").pop().trim());
    const a = frames(`${out}/catalog-held.mp4`), b = frames(`${out}/catalog-loaded.mp4`);
    check(a.length > 0 && a.length === b.length && a.every((x, i) => x === b[i]), `the two films are the same, frame for frame (${a.length} and ${b.length} frames)`);
  }
})().catch(e => { console.error(e); process.exit(1); });
