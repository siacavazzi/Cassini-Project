// Rig: a page made of the built index.html's own code: the steady-local script (window.cassiniPublicUrl, and in the
// new build cassiniSetRevisions) and head-quiet's slices.json line (sliceAsked), word for word. It then shows the four
// pictures at the addresses cassiniPublicUrl gives, as a camera window would after the landing screen.
//   node make_harness.mjs INDEX.html OUT.html FRAMES_URL TITLE
import fs from "node:fs";
const [, , index, out, frames, title] = process.argv;
const html = fs.readFileSync(index, "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const steady = scripts.find(s => s.includes("window.cassiniPublicUrlMaker = PUBLIC_URL"));
const slice = /  const sliceAsked = fetch\(`\$\{FRAMES\}\/frames\/slices\.json`[\s\S]*?\);\n(?!\s+\.then)/.exec(html)[0];
const PICS = [
  "/frames/movie/N1500060789_2.webp?size=512", "/frames/movie/N1600000000_1.webp?size=512",
  "/frames/N1500060789_2.webp?size=512", "/frames/movie/N1500070000_1.webp?size=512"];
fs.writeFileSync(out, `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${title}</title>
<style>body{font:15px -apple-system,sans-serif;background:#111;color:#ddd;margin:16px}h1{font-size:18px;margin:0 0 4px}
.g{display:grid;grid-template-columns:repeat(4,260px);gap:12px}.c img{width:260px;height:260px;object-fit:cover;display:block;background:#222}
.c div{font-size:12px;margin-top:4px;word-break:break-all;color:#9ab}.c b{display:block;font-size:13px;color:#fff}#sub{color:#aaa;margin-bottom:10px}</style>
</head><body><h1>${title}</h1><div id="sub"></div><div class="g" id="g"></div>
<script>window.cassiniPublic = true; window.cassiniFrames = ${JSON.stringify(frames)};</script>
<script>${steady}</script>
<script>
(async () => {
  const FRAMES = window.cassiniFrames;
${slice}
  const got = await sliceAsked;
  window.revisions = got && got.revisions;
  const g = document.getElementById("g");
  const loads = ${JSON.stringify(PICS)}.map(u => new Promise(res => {
    const c = document.createElement("div"); c.className = "c";
    const img = new Image(), url = window.cassiniPublicUrl(FRAMES + u);
    img.onload = img.onerror = () => res(url);
    img.src = url;
    const d = document.createElement("div"); d.textContent = url.slice(FRAMES.length); d.dataset.url = url;
    c.append(img, d); g.append(c);
  }));
  window.asked = await Promise.all(loads);
  window.ready = true;
})();
</script></body></html>`);
console.log(`${out}: steady-local ${steady.length} chars, slices line:\n${slice}`);
