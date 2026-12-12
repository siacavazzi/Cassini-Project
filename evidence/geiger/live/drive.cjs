// Geiger live check: plays the public page from 2008-06-30 08:00 at 600x with the counter at 100 %, records the page's
// own audio (tapped where it reaches the speakers) and the screen, counts clicks per second against mission time.
// usage: node drive.cjs URL OUTDIR
const { chromium } = require("playwright");
const fs = require("fs");
const [URL, OUT] = process.argv.slice(2);

const INIT = () => {
  window.__g = { clicks: [], ctxs: [], rec: null, chunks: [], recStart: null };
  const Orig = window.AudioContext;
  const taps = new WeakMap();
  // every node connected to a live context's speakers is also connected to a recorder's stream
  const conn = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dst, ...rest) {
    const r = conn.call(this, dst, ...rest);
    try {
      if (dst instanceof AudioDestinationNode && dst.context instanceof Orig) {
        const c = dst.context;
        if (!taps.has(c)) {
          const md = new MediaStreamAudioDestinationNode(c);
          taps.set(c, md);
          window.__g.ctxs.push(c);
          window.__g.md = md;
        }
        conn.call(this, taps.get(c));
      }
    } catch (e) { console.log("tap error " + e); }
    return r;
  };
  const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (when, ...rest) {
    try {
      const b = this.buffer;
      if (b && this.context instanceof Orig && Math.abs(b.duration - 0.012) < 0.001)
        window.__g.clicks.push(when || this.context.currentTime);
    } catch (e) {}
    return start.call(this, when, ...rest);
  };
};

(async () => {
  const browser = await chromium.launch({ channel: "chromium", args: ["--autoplay-policy=no-user-gesture-required", "--enable-gpu", "--use-angle=metal", "--ignore-gpu-blocklist"] });
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: OUT, size: { width: 1280, height: 720 } } });
  const errors = [];
  const t0 = Date.now();
  const page = await context.newPage();
  page.on("console", m => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("pageerror", e => errors.push("pageerror: " + e.message));
  page.on("requestfailed", r => { if (/radiation/.test(r.url())) errors.push("requestfailed " + r.url()); });
  await page.addInitScript(INIT);
  await page.goto(URL, { waitUntil: "load" });
  await page.waitForFunction(() => typeof state !== "undefined" && window.cassiniSettings && window.cassiniSound, null, { timeout: 120000 });
  await page.waitForTimeout(8000);   // let the first pictures arrive
  await page.evaluate(() => { cassiniSettings.set("sound.on", true); cassiniSettings.set("sound.geiger", 100); });
  await page.mouse.click(640, 700);   // the one click (bottom edge, away from windows)
  await page.evaluate(() => cassiniSound.radiation.load());
  const info = await page.evaluate(() => ({ playing: state.playing, speed: state.speed, et: state.et, ctxs: __g.ctxs.length,
    ctxState: __g.ctxs[0] && __g.ctxs[0].state }));
  console.log("after setup", JSON.stringify(info));
  // start recording the tapped audio
  await page.evaluate(() => {
    const md = __g.md; if (!md) throw new Error("no audio tap");
    const rec = new MediaRecorder(md.stream, { mimeType: "audio/webm;codecs=opus" });
    rec.ondataavailable = e => e.data.size && __g.chunks.push(e.data);
    rec.start(1000); __g.rec = rec; __g.recStart = Date.now(); __g.recCtx = __g.ctxs[0].currentTime;
  });
  if (!info.playing) await page.evaluate(() => setPlaying(true));
  const log = [];
  const sample = async (label) => log.push(await page.evaluate(l => ({ label: l, wall: Date.now(), ctxT: __g.ctxs[0].currentTime, et: state.et,
    utc: typeof etToUtc === "function" ? etToUtc(state.et) : null, playing: state.playing, dragging: !!state.dragging,
    rate: cassiniSound.radiation.rate(state.et), clicks: __g.clicks.length }), label));
  for (let i = 0; i < 40; i++) { await sample("play"); await page.waitForTimeout(1000); }
  // paused: no clicks
  await page.evaluate(() => setPlaying(false));
  await page.waitForTimeout(400);
  for (let i = 0; i < 5; i++) { await sample("paused"); await page.waitForTimeout(1000); }
  // scrubbing back through the belts (dragging the timeline): no clicks
  await page.evaluate(() => { setPlaying(true); state.dragging = true; });
  for (let i = 0; i < 5; i++) {
    await page.evaluate(i => setTime(utcToEt("2008-06-30T09:30:00") + i * 120), i);
    await page.waitForTimeout(400); await sample("scrub"); await page.waitForTimeout(600);
  }
  await page.evaluate(() => { state.dragging = false; setPlaying(false); });
  // a time before 2004 (no readings): silence while playing
  await page.evaluate(() => { setTime(utcToEt("2003-06-01T00:00:00")); setPlaying(true); });
  await page.waitForTimeout(500);
  for (let i = 0; i < 6; i++) { await sample("2003"); await page.waitForTimeout(1000); }
  const out = await page.evaluate(async () => {
    await new Promise(r => { __g.rec.onstop = r; __g.rec.stop(); });
    const b = new Blob(__g.chunks, { type: "audio/webm" });
    const u8 = new Uint8Array(await b.arrayBuffer());
    let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
    return { audio: btoa(s), clicks: __g.clicks, recStart: __g.recStart, recCtx: __g.recCtx };
  });
  fs.writeFileSync(OUT + "/audio.webm", Buffer.from(out.audio, "base64"));
  const video = page.video();
  await context.close();
  fs.renameSync(await video.path(), OUT + "/video.webm");
  fs.writeFileSync(OUT + "/log.json", JSON.stringify({ t0, recStart: out.recStart, recCtx: out.recCtx, clicks: out.clicks, log, errors }, null, 1));
  console.log("errors", errors.length, errors.slice(0, 5));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
