"""The Movie Editor's removed frames written as runs (drop=FIRST..LAST: every frame of that camera named from FIRST to
LAST): the frame server's cut (export.cut, export.dropped) and the page's (plan-local.js cut) keep the same pictures,
and a run keeps exactly the pictures its frames named one by one would.

Made-up frames, so it needs no data: two cameras' names in time order (some with a second part, _2), a few hundred
random cuts of names, runs, runs that overlap, runs the wrong way round, across cameras and half empty, with and
without kept targets and filter pairs.

  python web/test_cut_runs.py
"""
import sys; import os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "frames"), os.path.join(HERE, "replay"), os.path.dirname(HERE)]
import json, random, subprocess  # noqa: E401,E402

import export  # noqa: E402

PLAN_JS = os.path.join(HERE, "cassini-os", "src", "plan-local.js")
rnd = random.Random(20261208)

pics, t = [], 1483228800
for n in range(1200):
    t += rnd.choice((17, 60, 61, 300))
    cam = "N" if rnd.random() < 0.7 else "W"
    pics.append({"id": f"{cam}{t}_{2 if rnd.random() < 0.05 else 1}", "cam": cam, "t": float(t), "target": rnd.choice(("SATURN", "TITAN", "", "ENCELADUS")),
                 "filters": rnd.choice(("CL1/CL2", "CL1/GRN", "RED/CL2"))})
by = {c: sorted(e["id"] for e in pics if e["cam"] == c) for c in "NW"}


def named(words):
    """The words with every run written out as the names it covers (the meaning, worked out the slow way)."""
    out = set()
    for w in words:
        a, sep, b = w.partition("..")
        if not sep:
            out.add(w)
        elif a and b and a[0] == b[0] and a <= b:
            out |= {i for i in by.get(a[0], ()) if a <= i <= b}
    return out


cases = []
for k in range(400):
    words = []
    for _ in range(rnd.randint(0, 6)):
        c = rnd.choice("NW")
        i, j = sorted(rnd.sample(range(len(by[c])), 2))
        kind = rnd.random()
        if kind < 0.45:
            words.append(f"{by[c][i]}..{by[c][j]}")                      # a run
        elif kind < 0.55:
            words.append(f"{by[c][j]}..{by[c][i]}")                      # the wrong way round: nothing
        elif kind < 0.62:
            words.append(f"{by['N'][i % len(by['N'])]}..{by['W'][j % len(by['W'])]}")   # across cameras: nothing
        elif kind < 0.68:
            words.append(rnd.choice((f"..{by[c][i]}", f"{by[c][i]}..", "..", f"{by[c][i]}..{by[c][i]}", f"{c}0..{c}9")))
        elif kind < 0.75:
            words.append(f"{by[c][i][:-4]}..{by[c][j]}x")               # names no frame has, between frames
        else:
            words += rnd.sample(by[c], rnd.randint(1, 5))                 # names
    cut = {"drop": sorted(set(words))}
    if rnd.random() < 0.3:
        cut["targets"] = sorted(rnd.sample(["SATURN", "TITAN", "UNKNOWN", "ENCELADUS"], 2))
    if rnd.random() < 0.3:
        cut["filters"] = sorted(rnd.sample(["CL1/CL2", "CL1/GRN", "RED/CL2"], 2))
    cases.append({k: v for k, v in cut.items() if v})

got_py = [[e["id"] for e in export.cut(pics, {"cut": c})] for c in cases]
# a run is its frames named one by one
for c, got in zip(cases, got_py):
    plain = dict(c, drop=sorted(named(c.get("drop", ()))))
    want = [e["id"] for e in export.cut(pics, {"cut": {k: v for k, v in plain.items() if v}})]
    assert got == want, f"{c}: runs kept {len(got)} pictures, the same frames named kept {len(want)}"

NODE = r"""
const fs = require('fs'), vm = require('vm');
const m = { exports: {} };
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), { module: m, globalThis: {}, console }, { filename: process.argv[1] });
const job = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(job.cases.map(c => m.exports._.cut(job.pics, { cut: c }).map(e => e.id))));
"""
got_js = json.loads(subprocess.run(["node", "-e", NODE, PLAN_JS], input=json.dumps({"pics": pics, "cases": cases}), capture_output=True, text=True, check=True).stdout)
bad = [i for i, (a, b) in enumerate(zip(got_py, got_js)) if a != b]
assert not bad, f"{len(bad)} cuts differ between the server and the page, the first: {cases[bad[0]]} ({len(got_py[bad[0]])} vs {len(got_js[bad[0]])} pictures)"
some = sum(1 for c, g in zip(cases, got_py) if len(g) < len(pics))
print(f"{len(cases)} cuts of {len(pics)} made-up frames: the server and the page keep the same pictures, and every run keeps what its frames named one by one keep ({some} cuts removed something)")
print("ok")
