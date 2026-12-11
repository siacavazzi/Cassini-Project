// Movie Editor at scale (public page): node editor.cjs BASE FROM UNTIL OUT.json
// Opens the editor on the stretch, times listing, the strip, the pictures made ahead and the brightness measuring,
// then times each operation (step, click, range pick, pick all, remove, undo, keep only, chips, camera tab, level
// point, play) with the editor's own functions timed inside. Samples Chrome's memory throughout.
// env: HEADED=1, MAXGB (24), NOPREP=1 (press Open now instead of waiting for the pictures made ahead), PREPMAX seconds
const { chromium } = require("playwright-core");
const fs = require("fs"), cp = require("child_process");
const [base, FROM, UNTIL, out] = process.argv.slice(2);
const env = process.env, MAXGB = +(env.MAXGB || 24);
const sh = c => { try { return cp.execSync(c, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }); } catch (e) { return ""; } };
const timed = (name, sig, anchor) => [anchor || `function ${name}(${sig}) {`,
  `function ${name}(...a) { const t = performance.now(); try { return ${name}0(...a); } finally { const d = performance.now() - t, r = __F.${name} || (__F.${name} = { n: 0, ms: 0, max: 0 }); r.n++; r.ms += d; if (d > r.max) r.max = d; } }\n  function ${name}0(${sig}) {` + (anchor ? anchor.slice(`function ${name}(${sig}) {`.length) : "")];
const PATCHES = [
  timed("strip", ""), timed("stripState", ""), timed("graph", ""), timed("graph", "moved"), timed("stripWindow", ""), timed("pos", ""), timed("side", ""), timed("remember", ""), timed("evs", ""),
  timed("sideLevels", ""), timed("select", "i, how = {}"), timed("sideLook", ""), timed("recipe", ""), timed("thumb", "img, e"),
  timed("render", "", `function render() {\n    $("meempty").hidden = `),
  timed("changed", "", `function changed() {\n    if (!ME.showOut && ME.frames[ME.sel]`),
  timed("paint", "", `function paint() {\n    const r = ren();`),
  ...(env.PATCHES ? JSON.parse(fs.readFileSync(env.PATCHES, "utf8")) : []),
];

(async () => {
  const origin = new URL(base).origin;
  const br = await chromium.launch({ channel: "chrome", headless: !env.HEADED,
    args: [`--unsafely-treat-insecure-origin-as-secure=${origin}`, "--enable-precise-memory-info", "--ignore-certificate-errors", "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"] });
  const ctx = await br.newContext({ viewport: { width: 1680, height: 1000 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const logs = [];
  page.on("pageerror", e => { logs.push("PAGEERROR " + e.message); console.log("PAGEERROR", e.message); });
  page.on("console", m => { if (/warn|error/.test(m.type()) && logs.length < 200) logs.push(m.type() + " " + m.text().slice(0, 300)); });
  page.on("crash", () => { console.log("PAGE CRASHED"); logs.push("PAGE CRASHED"); });
  const cdp = await ctx.newCDPSession(page), bcdp = await br.newBrowserCDPSession();
  const notFound = [];
  await cdp.send("Fetch.enable", { patterns: [{ urlPattern: "*", resourceType: "Document", requestStage: "Response" }] });
  cdp.on("Fetch.requestPaused", async ev => {
    try {
      const { body, base64Encoded } = await cdp.send("Fetch.getResponseBody", { requestId: ev.requestId });
      let text = base64Encoded ? Buffer.from(body, "base64").toString("utf8") : body;
      if (text.includes("cassiniPublic")) for (const [a, b] of PATCHES) { if (text.split(a).length !== 2) notFound.push(a.slice(0, 60)); else text = text.replace(a, () => b); }
      await cdp.send("Fetch.fulfillRequest", { requestId: ev.requestId, responseCode: ev.responseStatusCode || 200,
        responseHeaders: (ev.responseHeaders || []).filter(h => !/^content-(length|encoding)$/i.test(h.name)), body: Buffer.from(text).toString("base64") });
    } catch (e) { console.log("patch failed", e.message); await cdp.send("Fetch.continueRequest", { requestId: ev.requestId }).catch(() => {}); }
  });
  await page.addInitScript(() => {
    try { localStorage.clear(); } catch (e) {}
    window.__F = {};
    const R = window.__R = {};
    const kindOf = u => {
      let p; try { p = new URL(u); } catch (e) { return u.startsWith("blob:") ? "blob" : "other"; }
      const q = p.searchParams, path = p.pathname;
      if (p.protocol === "blob:") return "blob";
      if (/\.json$/.test(path)) return path.startsWith("/frames/") ? "table" : path.startsWith("/data/") ? "data" : "json";
      if (/^\/data\//.test(path)) return "data";
      if (/^\/frames\/movie\//.test(path)) return (q.get("mode") === "rolling" ? "rolling" : q.get("color") === "0" ? "plane" : "movie") + ":" + (q.get("size") || "");
      const m = /^\/frames\/(mosaic|color|processed)\//.exec(path);
      if (m) return (q.get("warm") ? "note" : m[1]) + ":" + (q.get("size") || "");
      if (/^\/frames\/[NW]\d{10}_\d+\.webp$/.test(path)) return "frame:" + (q.get("size") || "");
      return "other";
    };
    new PerformanceObserver(l => { for (const e of l.getEntries()) {
      const k = kindOf(e.name), r = R[k] || (R[k] = { n: 0, s: 0, bytes: 0, cached: 0, failed: 0 });
      r.n++; r.s += e.duration / 1000; r.bytes += e.transferSize || 0; if (!e.transferSize && e.decodedBodySize) r.cached++; if (e.responseStatus >= 400) r.failed++;
    } }).observe({ type: "resource", buffered: true });
    // long tasks: how long the page was frozen
    window.__L = { n: 0, ms: 0, max: 0 };
    try { new PerformanceObserver(l => { for (const e of l.getEntries()) { __L.n++; __L.ms += e.duration; if (e.duration > __L.max) __L.max = e.duration; } }).observe({ type: "longtask", buffered: true }); } catch (e) {}
  });
  const u = new URL(base); u.searchParams.set("t", FROM); u.searchParams.set("play", "0"); u.searchParams.set("welcome", "0");
  await page.goto(u.href, { timeout: 300000 });
  await page.waitForFunction("document.getElementById('loading').hidden && typeof catalog !== 'undefined' && catalog && window.cassiniExport && window.cassiniMovieEdit", null, { timeout: 300000 });
  if (notFound.length) console.log("PATCH NOT FOUND", notFound);
  await page.waitForTimeout(2500);

  const mem = { max: {}, maxTotal: 0, maxFoot: 0, series: [] };
  let stopMem = false, aborted = "", phase = "load";
  const sample = async () => {
    let ps; try { ps = (await bcdp.send("SystemInfo.getProcessInfo")).processInfo; } catch (e) { return null; }
    const rss = {}; let total = 0, foot = 0; const fp = {};
    for (const line of sh(`ps -o pid=,rss= -p ${ps.map(p => p.id).join(",")}`).trim().split("\n")) {
      const [pid, kb] = line.trim().split(/\s+/).map(Number), p = ps.find(x => x.id === pid); if (!p) continue;
      rss[p.type] = (rss[p.type] || 0) + kb / 1048576; total += kb / 1048576;
    }
    const o = sh(`/usr/bin/footprint ${ps.map(p => `-p ${p.id}`).join(" ")} 2>/dev/null | grep "Footprint:"`);
    for (const m of o.matchAll(/\[(\d+)\][^\n]*?Footprint:\s*([\d.]+)\s*(KB|MB|GB)/g)) {
      const gb = +m[2] * { KB: 1 / 1048576, MB: 1 / 1024, GB: 1 }[m[3]], p = ps.find(x => x.id === +m[1]);
      foot += gb; if (p) fp[p.type] = (fp[p.type] || 0) + gb;
    }
    return { rss, total, foot, fp, free: +sh("sysctl -n kern.memorystatus_level") || null };
  };
  const t0 = Date.now();
  const loop = (async () => {
    while (!stopMem) {
      const s = await sample();
      if (s) {
        for (const k in s.fp) mem.max["foot:" + k] = Math.max(mem.max["foot:" + k] || 0, s.fp[k]);
        mem.maxTotal = Math.max(mem.maxTotal, s.total); mem.maxFoot = Math.max(mem.maxFoot, s.foot);
        mem.series.push({ t: +((Date.now() - t0) / 1000).toFixed(0), phase, foot: +s.foot.toFixed(2), renderer: +(s.fp.renderer || 0).toFixed(2), gpu: +(s.fp.GPU || 0).toFixed(2), free: s.free });
        if (Math.max(s.foot, s.total) > MAXGB || (s.free != null && s.free < 12)) { aborted = `memory guard: chrome ${Math.max(s.foot, s.total).toFixed(1)} GB, system level ${s.free}`; console.log("ABORT", aborted); stopMem = true; try { await br.close(); } catch (e) {} }
      }
      await new Promise(r => setTimeout(r, 3000));
    }
  })();
  const memNow = () => (mem.series.length ? mem.series[mem.series.length - 1] : null);

  const result = { base, FROM, UNTIL, chrome: br.version(), notFound, ops: {}, timeline: [] };
  const write = () => { if (out) fs.writeFileSync(out, JSON.stringify({ ...result, mem, logs, aborted }, null, 1)); };
  const state = () => page.evaluate(() => {
    const ME = cassiniMovieEdit.state, L = cassiniMovieEdit.loading, card = document.getElementById("mecard"), PH = window.cassiniPicturesHere;
    return { frames: ME.frames.length, loading: ME.loading, planned: !!(L && L.plan), planTook: L && L.planTook, job: L && L.job ? { state: L.job.state, done: L.job.done, total: L.job.total, took: L.job.took, errors: L.job.errors, dropped: L.job.dropped } : null,
      small: card.classList.contains("loading"), lv: { done: ME.lv.done, total: ME.lv.total, error: ME.lv.error, ready: ME.lv.ready }, kept: PH ? { n: PH.count, bytes: PH.bytes, dropped: PH.dropped } : null,
      heap: performance.memory ? performance.memory.usedJSHeapSize : 0, long: { ...window.__L }, F: JSON.parse(JSON.stringify(window.__F)), R: JSON.parse(JSON.stringify(window.__R)) };
  });
  try {
    // ---------- open ----------
    phase = "open";
    await page.evaluate(([FROM, UNTIL]) => { window.__open = performance.now(); cassiniMovieEdit.open({ a: utcToEt(FROM), b: utcToEt(UNTIL) }); }, [FROM, UNTIL]);
    let listed = null, last = 0, prepDone = null;
    for (;;) {
      await new Promise(r => setTimeout(r, 1000));
      if (aborted) break;
      const s = await state(), t = (Date.now() - t0) / 1000;
      if (!listed && s.planned && !s.loading) { listed = { t, frames: s.frames, planTook: s.planTook, strip: s.F.strip, long: s.long }; result.listed = listed; console.log("listed", JSON.stringify(listed)); phase = "prep"; if (env.NOPREP) { await page.evaluate(() => document.getElementById("mlnow").click()); } }
      if (Date.now() - last > 20000) { last = Date.now(); const m = memNow(); result.timeline.push({ t: +t.toFixed(0), job: s.job, lv: s.lv, kept: s.kept, heap: s.heap, foot: m && m.foot }); console.log(t.toFixed(0) + "s", JSON.stringify({ job: s.job, lv: s.lv, kept: s.kept, foot: m && m.foot })); write(); }
      if (listed && (env.NOPREP || (s.job && !/^(queued|planning|making|waiting|finishing)$/.test(s.job.state)))) { prepDone = { t, job: s.job, kept: s.kept }; break; }
      if (env.PREPMAX && listed && t - listed.t > +env.PREPMAX) { prepDone = { t, job: s.job, kept: s.kept, cut: true }; await page.evaluate(() => { const b = document.getElementById("mlnow"); if (document.getElementById("mecard").classList.contains("loading")) b.click(); }); break; }
    }
    result.prep = prepDone; console.log("prep", JSON.stringify(prepDone));
    if (aborted) throw new Error(aborted);
    await page.waitForTimeout(2500);
    const s1 = await state();
    result.afterOpen = { F: s1.F, R: s1.R, long: s1.long, heap: s1.heap, lv: s1.lv, mem: memNow(),
      dom: await page.evaluate(() => ({ all: document.querySelectorAll("*").length, strip: document.querySelectorAll("#mestrip .meth").length, imgsLoaded: [...document.querySelectorAll("#mestrip img")].filter(i => i.naturalWidth > 0).length,
        cams: cassiniExport.state.cams, small: document.getElementById("mecard").classList.contains("loading"), front: document.getElementById("mecard").classList.contains("front") })) };
    console.log("afterOpen", JSON.stringify(result.afterOpen.dom), JSON.stringify(result.afterOpen.mem));
    write();

    // ---------- operations ----------
    phase = "ops";
    const perf = async () => { const m = {}; for (const x of (await cdp.send("Performance.getMetrics")).metrics) m[x.name] = x.value; return m; };
    await cdp.send("Performance.enable");
    const op = async (name, body, reps = 1) => {
      const m0 = await perf();
      const r = await page.evaluate(async ([body, reps]) => {
        const ME = cassiniMovieEdit.state, strip = document.getElementById("mestrip");
        const key = (k, o = {}) => window.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...o }));
        // (the page before the change holds a button for every frame; after it, only the rows in view: reveal brings a frame's row in, as scrolling to it would)
        const E = cassiniMovieEdit, old = !E.visible;
        const vis = () => old ? [...ME.frames.keys()].filter(i => { const b = strip.children[i]; return b && !b.hidden; }) : E.visible();
        const btn = i => old ? strip.children[i] : strip.querySelector(`.meth[data-i="${i}"]`) || (E.reveal(i), strip.querySelector(`.meth[data-i="${i}"]`));
        const click = (i, o = {}) => btn(i).dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, ...o }));
        const fn = new Function("ME", "strip", "key", "vis", "click", "n", body);
        const runs = [];
        for (let n = 0; n < reps; n++) {
          for (const k in __F) delete __F[k];
          const t = performance.now();
          await fn(ME, strip, key, vis, click, n);
          const sync = performance.now() - t;
          void strip.offsetHeight; void document.getElementById("mecard").getBoundingClientRect();
          const layout = performance.now() - t;
          await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
          runs.push({ sync, layout, frame: performance.now() - t, F: JSON.parse(JSON.stringify(__F)) });
        }
        const med = k => { const a = runs.map(r => r[k]).sort((x, y) => x - y); return a[a.length >> 1]; };
        const F = {}; for (const r of runs) for (const k in r.F) { F[k] = F[k] || { n: 0, ms: 0 }; F[k].n += r.F[k].n; F[k].ms += r.F[k].ms; }
        for (const k in F) { F[k].ms = +(F[k].ms / runs.length).toFixed(2); F[k].n = +(F[k].n / runs.length).toFixed(1); }
        return { reps, sync: +med("sync").toFixed(1), layout: +med("layout").toFixed(1), frame: +med("frame").toFixed(1), worst: +Math.max(...runs.map(r => r.frame)).toFixed(1), F,
          sel: ME.sel, picked: ME.picked.size, drop: ME.drop.size, recipe: cassiniMovieEdit.recipe().length };
      }, [body, reps]);
      // the browser's own accounting for the whole op, per repetition (ms): script, style, layout, and all main-thread tasks
      const m1 = await perf(); r.cpu = {}; for (const [k, n] of [["script", "ScriptDuration"], ["style", "RecalcStyleDuration"], ["layout", "LayoutDuration"], ["task", "TaskDuration"]]) r.cpu[k] = +((m1[n] - m0[n]) * 1000 / reps).toFixed(1);
      r.nodes = m1.Nodes;
      result.ops[name] = r; console.log(name, JSON.stringify(r)); write();
      await page.waitForTimeout(700);
      return r;
    };
    await op("step next (arrow key)", `key("ArrowRight")`, 25);
    await op("click a frame far along", `const v = vis(); click(v[Math.floor(v.length * (0.3 + 0.02 * n))])`, 8);
    await op("shift-click a run of 1,000", `const v = vis(), a = Math.floor(v.length * 0.1); click(v[a]); click(v[Math.min(v.length - 1, a + 999)], { shiftKey: true })`, 3);
    await op("pick all (Cmd-A)", `key("a", { metaKey: true })`, 3);
    await op("let go (Esc)", `key("Escape")`, 1);
    await op("remove one frame (Delete)", `key("Delete")`, 8);
    await page.waitForTimeout(2500);
    await op("undo", `key("z", { metaKey: true })`, 8);
    await page.waitForTimeout(2500);
    await op("leave a target out (chip)", `const c = document.querySelectorAll("#metargets button"); c[Math.min(n, c.length - 1)].click()`, 3);
    await page.waitForTimeout(2500);
    await op("undo chips", `key("z", { metaKey: true })`, 3);
    await op("leave a filter out (chip)", `const c = document.querySelectorAll("#mefilters button"); c[Math.min(n, c.length - 1)].click()`, 3);
    await page.waitForTimeout(2500);
    await op("undo filter chips", `key("z", { metaKey: true })`, 3);
    await op("other camera tab", `const t = [...document.querySelectorAll("#metabs button[role=tab]")]; const o = t.find(b => b.getAttribute("aria-selected") !== "true"); if (o) o.click()`, 2);
    await op("add a level point (double-click graph)", `const g = document.getElementById("melevels"), r = g.getBoundingClientRect(); g.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, clientX: r.left + r.width * (0.2 + 0.2 * n), clientY: r.top + r.height / 2 }))`, 3);
    await page.waitForTimeout(2500);
    await op("step next with level points", `key("ArrowRight")`, 15);
    // Keep only 200 picked frames: every other frame is listed in the recipe as removed
    await op("pick 200 then Keep only (K)", `const v = vis(), a = Math.floor(v.length * 0.5); click(v[a]); click(v[Math.min(v.length - 1, a + 199)], { shiftKey: true }); key("k")`, 1);
    await page.waitForTimeout(3500);
    result.afterKeep = await page.evaluate(async () => {
      const ME = cassiniMovieEdit.state, EX = cassiniExport, r = cassiniMovieEdit.recipe();
      let stored = null; try { stored = (localStorage.getItem("cassini-movie-edits") || "").length; } catch (e) { stored = String(e); }
      EX.mark(ME.a, ME.b, "new");
      const key = EX.params(), t = performance.now(), got = await EX.planOf(key);
      return { drop: ME.drop.size, recipeChars: r.length, linkChars: encodeURIComponent(r).length, stored, exportKeyChars: key.length, planMs: performance.now() - t, planCount: got.ok ? got.plan.count : got.error };
    });
    console.log("afterKeep", JSON.stringify(result.afterKeep));
    await op("step next after Keep only", `key("ArrowRight")`, 15);
    await op("undo Keep only", `key("z", { metaKey: true })`, 1);
    await page.waitForTimeout(3000);
    // Play at 30 pictures a second for 10 s: how many it shows
    phase = "play";
    result.play = await page.evaluate(async () => {
      // from the film's first frame (its pictures are made by now), at the movie's own rate and then at 30 a second: how many frames it shows a second
      const ME = cassiniMovieEdit.state, E = cassiniMovieEdit, strip = document.getElementById("mestrip"), out = {};
      const first = E.visible ? E.visible()[0] : [...strip.children].findIndex(b => !b.hidden);
      for (const fps of [5, 30]) {
        cassiniSettings.set("movie.fps", fps);
        const b0 = E.visible ? (E.reveal(first), strip.querySelector(`.meth[data-i="${first}"]`)) : strip.children[first];
        b0.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        await new Promise(r => setTimeout(r, 1500));
        for (const k in __F) delete __F[k];
        let steps = 0, last = ME.sel, on = true, worst = 0, lt = performance.now();
        const watch = () => { const now = performance.now(); if (ME.sel !== last) { steps++; last = ME.sel; } worst = Math.max(worst, now - lt); lt = now; if (on) requestAnimationFrame(watch); };
        requestAnimationFrame(watch);
        const t = performance.now(); document.getElementById("meplay").click();
        await new Promise(r => setTimeout(r, 10000));
        const s = (performance.now() - t) / 1000; document.getElementById("meplay").click(); on = false;
        out["fps" + fps] = { asked: window.cassiniMovie && window.cassiniMovie.fps ? window.cassiniMovie.fps() : fps, shown: +(steps / s).toFixed(1), worstGapMs: Math.round(worst), F: JSON.parse(JSON.stringify(__F)) };
        await new Promise(r => setTimeout(r, 800));
      }
      return out;
    });
    console.log("play", JSON.stringify(result.play));
    // the strip scrolled to its middle and end: pictures asked for
    phase = "scroll";
    result.scroll = await page.evaluate(async () => {
      const strip = document.getElementById("mestrip"), n0 = [...strip.querySelectorAll("img")].filter(i => i.naturalWidth > 0).length;
      const t = performance.now();
      for (const f of [0.25, 0.5, 0.75, 1]) { strip.scrollTop = strip.scrollHeight * f; await new Promise(r => setTimeout(r, 1500)); }
      return { before: n0, after: [...strip.querySelectorAll("img")].filter(i => i.naturalWidth > 0).length, s: (performance.now() - t) / 1000, height: strip.scrollHeight };
    });
    console.log("scroll", JSON.stringify(result.scroll));
    const s2 = await state();
    result.end = { lv: s2.lv, R: s2.R, long: s2.long, heap: s2.heap, kept: s2.kept, mem: memNow() };
    // the brightness measuring: how fast it goes (it runs from the moment the editor opens)
    if (s2.lv.total && s2.lv.done < s2.lv.total) {
      phase = "levels";
      const a = s2.lv.done, ta = Date.now();
      await page.waitForTimeout(+(env.LEVELS_WAIT || 60) * 1000);
      const s3 = await state();
      result.levelsRate = { perSecond: +((s3.lv.done - a) / ((Date.now() - ta) / 1000)).toFixed(2), done: s3.lv.done, total: s3.lv.total, R: s3.R };
      console.log("levels", JSON.stringify(result.levelsRate));
    }
  } catch (e) { result.error = String(e && e.stack || e).slice(0, 800); console.log("ERROR", result.error); }
  stopMem = true; await loop.catch(() => {});
  write();
  try { await br.close(); } catch (e) {}
  console.log("peak chrome GB (footprint)", mem.maxFoot.toFixed(2), JSON.stringify(mem.max));
})();
