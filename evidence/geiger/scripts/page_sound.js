// harness: sound.html's own script in Chromium with stub settings; renders the film sound for a stretch with only
// the radiation counter (and optionally the spacecraft tones) audible. args: rootdir t0iso seconds speed out.wav [hum]
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path'), http = require('http');
const [root, t0, seconds, speed, out, hum] = process.argv.slice(2);
const src = fs.readFileSync(path.join(root, 'src/sound.html'), 'utf8');
const script = src.slice(src.indexOf('<script>') + 8, src.lastIndexOf('</script>'));
const page = `<!doctype html><html><body><div id="sgear"></div><script>
const J2000_MS = Date.UTC(2000, 0, 1, 11, 58, 55, 816);
const LEAPS = [[Date.UTC(1999, 0, 1), 32], [Date.UTC(2006, 0, 1), 33], [Date.UTC(2009, 0, 1), 34], [Date.UTC(2012, 6, 1), 35], [Date.UTC(2015, 6, 1), 36], [Date.UTC(2017, 0, 1), 37]];
function leapAt(ms) { let n = 31; for (const [w, k] of LEAPS) if (ms >= w) n = k; return n; }
function utcToEt(iso) { const ms = Date.parse(iso.endsWith("Z") ? iso : iso + "Z"); return (ms - J2000_MS) / 1000 + (leapAt(ms) - 32); }
const V = {}, defs = {};
window.cassiniSettings = { define(d) { defs[d.key] = d; V[d.key] = d.value; }, get: k => V[k], set(k, v) { V[k] = v; }, on() {} };
var catalog = { target: ["JANUS"], km_per_px: [1], id: ["x"], obs: ["o"] }, bodies = {}, encounters = [], tracks = {};
</script><script>${script}</script></body></html>`;
const srv = http.createServer((q, r) => {
  if (q.url === '/') { r.setHeader('content-type', 'text/html'); return r.end(page); }
  const f = path.join(root, decodeURIComponent(q.url)); if (!fs.existsSync(f)) { r.statusCode = 404; return r.end(); }
  r.end(fs.readFileSync(f));
}).listen(0, async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  p.on('console', m => console.log('page:', m.text())); p.on('pageerror', e => console.log('ERR', e.message));
  await p.goto(`http://127.0.0.1:${srv.address().port}/`);
  const res = await p.evaluate(async ([t0, seconds, speed, hum]) => {
    const S = window.cassiniSettings;
    for (const k of ['sound.chimes', 'sound.chords', 'sound.mosaic', 'sound.crescendo']) S.set(k, 0);
    S.set('sound.hum', hum ? 25 : 0);
    const et0 = utcToEt(t0), ev = [];
    for (let t = 0; t <= seconds; t += 0.25) ev.push({ t, cam: 'N', k: 0, nm: 0, et: et0 + t * speed });
    await cassiniSound.radiation.load();
    const rates = ev.filter((e, i) => i % 4 == 0).map(e => [e.t, +cassiniSound.radiation.rate(e.et).toFixed(2)]);
    const buf = await cassiniSound.render(ev, seconds, 48000, { speed });
    const L = buf.getChannelData(0), R = buf.getChannelData(1), pcm = new Int16Array(L.length * 2);
    for (let i = 0; i < L.length; i++) { pcm[2 * i] = Math.max(-1, Math.min(1, L[i])) * 32767; pcm[2 * i + 1] = Math.max(-1, Math.min(1, R[i])) * 32767; }
    let s = ''; const u8 = new Uint8Array(pcm.buffer); for (let i = 0; i < u8.length; i += 32768) s += String.fromCharCode.apply(null, u8.subarray(i, i + 32768));
    return { rates, pcm: btoa(s) };
  }, [t0, +seconds, +speed, !!hum]);
  const pcm = Buffer.from(res.pcm, 'base64'), h = Buffer.alloc(44);
  h.write('RIFF', 0); h.writeUInt32LE(36 + pcm.length, 4); h.write('WAVEfmt ', 8); h.writeUInt32LE(16, 16); h.writeUInt16LE(1, 20); h.writeUInt16LE(2, 22);
  h.writeUInt32LE(48000, 24); h.writeUInt32LE(192000, 28); h.writeUInt16LE(4, 32); h.writeUInt16LE(16, 34); h.write('data', 36); h.writeUInt32LE(pcm.length, 40);
  fs.writeFileSync(out, Buffer.concat([h, pcm])); console.log(JSON.stringify(res.rates)); await b.close(); srv.close();
});
