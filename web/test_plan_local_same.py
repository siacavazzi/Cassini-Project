#!/usr/bin/env python3
"""
The page's film plan folds a frame that plays as the picture before it exactly as the frame server's does
(plan-local.js shownOnce = export.shown_once): the Movie Editor's list and a film made on the public site show each
picture once (Sam, 2026-12-10: stepping Jupiter's 2000 approach movie in the editor showed the same picture again and
again, 373 frames for 66 pictures). The page reads the passes' kind tables (obs_mosaic.kind_of: rolling_same,
movie_same, mosaic_steps) and pass lists, the server obs_mosaic's runs and reports; both are fed the same made-up
passes here, with repeat exposures the passes leave out, frames of no run, and both cameras, and must keep the same
frames, each naming the same frames folded into it; and the editor's cut after it (by name, target, filters) keeps the
same pictures, a picture staying when it or a frame folded into it is of a kept target and filter pair.

  python web/test_plan_local_same.py
"""
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "frames"))
import export  # noqa: E402
import obs_mosaic  # noqa: E402

PLAN_JS = os.path.join(HERE, "cassini-os", "src", "plan-local.js")
rng = random.Random(1210)

# made-up passes: (cam, kind, frames); some frames left out of the pass (repeat exposures), some of no run
passes, frame_of = [], {}
for p in range(12):
    cam = "NW"[p % 2]
    kind = ("mosaic_movie", "movie", "mosaic")[p % 3]
    n = rng.randint(6, 30)
    frames, out = [], []
    for j in range(n):
        fid = f"{cam}{1000 * p + j}_1"
        if j and rng.random() < 0.25:
            out.append(fid)           # left out: plays as the newest listed frame at it
        else:
            frames.append(fid)
    u = {"key": ("T", f"OBS{p}", cam, 0), "kind": kind, "mosaic": kind != "movie", "movie": kind == "movie",
         "frames": [[0, f, "F", float(k)] for k, f in enumerate(frames)], "all": frames + out}
    passes.append(u)
# a run table per pass: runs of frames in a row that play as one picture, some frames of none
for u in passes:
    ids = [f[1] for f in u["frames"]]
    runs, first = {}, None
    for k, fid in enumerate(ids):
        if k and rng.random() < 0.6 and first is not None:
            runs[first] = first
            runs[fid] = first
        elif rng.random() < 0.15:
            first = None              # a frame of no run (rolling: a layout with tiles not made)
        else:
            first = fid
    u["runs"] = runs
    u["steps"] = sorted({k for k in range(len(ids)) if rng.random() < 0.4} | {len(ids) - 1})
    u["listed"] = {}
    for fid in u["all"]:
        newest = max((k for k, x in enumerate(ids) if int(x[1:-2]) <= int(fid[1:-2])), default=-1)
        u["listed"][fid] = newest
        frame_of[fid] = u

# the film's entries: the passes' frames interleaved in time, both cameras
pics = []
for u in passes:
    try_kind = {"mosaic_movie": "rolling", "movie": "movie", "mosaic": "mosaic"}[u["kind"]]
    for fid in u["all"]:
        e = {"id": fid, "cam": fid[0], "t": float(int(fid[1:-2])), "try": [[try_kind, fid], ["processed", fid]],
             "target": rng.choice(["JUPITER", "IO", None]), "filters": rng.choice(["CL1/CL2", "CL1/IR1", "BL1/CL2"])}
        if u["kind"] == "mosaic":
            e["pass"] = "|".join(map(str, u["key"]))
        pics.append(e)
pics.sort(key=lambda e: (e["t"] % 997, e["id"]))   # shuffled passes, each in its own time order
pics.sort(key=lambda e: (int(e["id"][1:-2]) // 1000 % 3, int(e["id"][1:-2])))

# ---- the server: obs_mosaic answering from the made-up passes ----
def unit_of(fid):
    u = frame_of.get(fid)
    return (u, u["listed"][fid]) if u else None


def movie_shown(fid, size, cache, trail=0, centre=True, steady=0, exposure=0):
    u, n = unit_of(fid)
    at = u["frames"][n][1]
    return (tuple(u["key"]), u["runs"].get(at, at))


obs_mosaic.unit_of = unit_of
obs_mosaic.movie_shown = movie_shown
obs_mosaic.rolling_runs = lambda u, cache, laps=1, fade=(0, 0): u["runs"]
obs_mosaic._plan_if_made = lambda u, cache: {}
obs_mosaic.mosaic_steps = lambda u, p: u["steps"]
for tiles in (False, True):
    opt = {"size": 1024, "movie": {"complete": tiles}}
    folded = export.shown_once([dict(e) for e in pics], opt, cache="cache")
    want = [[e["id"], e.get("same") or []] for e in folded]
    CUTS = [{"filters": ["CL1/IR1"]}, {"targets": ["IO"]}, {"targets": ["UNKNOWN"], "filters": ["CL1/CL2"]},
            {"drop": [want[3][0], want[-1][0]], "filters": ["BL1/CL2"]}, {"drop": [want[5][0]]}]
    want_cut = []
    for c in CUTS:
        got_c = export.cut([dict(e, _kinds=list(e.get("_kinds", []))) for e in folded], {"cut": c})
        assert not any("_kinds" in e for e in got_c)
        want_cut.append([e["id"] for e in got_c])
    # a picture whose own frame the cut would take out, kept for a frame folded into it
    by_id = {e["id"]: e for e in folded}
    for_folded = sum(1 for c, ids in zip(CUTS, want_cut) if c.get("filters") for i in ids
                     if by_id[i]["filters"] not in c["filters"])
    assert for_folded > 5, f"only {for_folded} pictures kept for a folded frame"

    # ---- the page: plan-local.js shownOnce over the kind tables and pass lists the page reads ----
    tables = {}
    for u in passes:
        ids = [f[1] for f in u["frames"]]
        t = {"kind": u["kind"], "mosaic": u["mosaic"], "movie": u["movie"]}
        if u["kind"] == "mosaic_movie":
            t["rolling_same"] = u["runs"]
        elif u["kind"] == "movie":
            t["movie_same"] = {"1": u["runs"], "0": {}}
        else:
            t["mosaic_steps"] = [ids[k] for k in u["steps"]]
        for fid in u["all"]:
            n = u["listed"][fid]
            tables[fid] = {"table": t, "listed": ids[n] if n >= 0 else None}
    job = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({"pics": pics, "tables": tables, "cuts": CUTS,
               "opt": {"movie": {"complete": tiles, "laps": 1, "fade": 0, "trail": 0}}}, job)
    job.close()
    NODE = r"""
    const fs = require('fs'), vm = require('vm');
    const [file, jobFile] = process.argv.slice(1);
    const m = { exports: {} };
    vm.runInNewContext(fs.readFileSync(file, 'utf8'), { module: m, globalThis: {}, console }, { filename: file });
    const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
    m.exports.shownOnce(job.pics, job.opt, async id => job.tables[id].table, async id => job.tables[id].listed)
      .then(out => console.log(JSON.stringify({
        same: out.map(e => [e.id, e.same || []]),
        cut: job.cuts.map(c => m.exports._.cut(out.map(e => Object.assign({}, e, { _kinds: (e._kinds || []).slice() })), { cut: c })
          .map(e => { if ("_kinds" in e) throw new Error("_kinds left on " + e.id); return e.id; }))
      })));
    """
    res = json.loads(subprocess.run(["node", "-e", NODE, PLAN_JS, job.name], capture_output=True, text=True, check=True).stdout)
    os.unlink(job.name)
    got = res["same"]
    for c, g, w in zip(CUTS, res["cut"], want_cut):
        assert g == w, f"tiles={tiles} cut {c}: page keeps {len(g)}, server {len(w)}"
    print(f"  cuts after the fold keep {[len(w) for w in want_cut]} of {len(want)} pictures; page = server")
    assert got == want, f"tiles={tiles}: page {len(got)} pictures, server {len(want)}; first difference " + \
        str(next(((a, b) for a, b in zip(got, want) if a != b), None))
    folded = sum(len(s) for _, s in want)
    assert folded > 20, folded
    print(f"{'whole mosaics' if tiles else 'tile by tile'}: {len(pics)} frames, {len(want)} pictures, {folded} folded; page = server")
print("ok")
