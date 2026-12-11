"""A mosaic movie's place never stays more than one lap behind the others (_overdue):

1. A copy with lines lost past MOVIE_LOST (patchy, but placed, lit and not partial) holds its place's fit copy before
   it up for one lap at most. When every later copy of that filter at the place lost lines (2006's halo search,
   024SA HALOSRCHF001: its fifth place's GRN lost 3-5% of every copy after the first, and the place stayed on lap 1
   through fifteen more laps), the newest is drawn from the lap after the last fit one, in colour (set_laps) and in a
   pass of one filter (rolling_layout's hold) alike.
2. A partial copy (most of the frame lost), one SPICE could not place, one with nothing lit (empty) and one a movie
   holds for its lost lines (lost_held: lines lost across the picture, 095SA NPOLEDYN001's combs, or past
   MOVIE_HOLD_LOST) still hold.
3. The pictures of a pass the rule does not change keep their names (the layout's name, which the cache files are
   named by): a pass with no lost lines, one whose lossy copies are each followed by a fit one within a lap, and one
   whose place lost lines in a filter from its first copy on (no fit copy to hold up).
Run: python web/test_mosaic_stuck_place.py"""
import json
import os
import sys
import tempfile
import atexit, shutil  # noqa: E402
# every temporary folder and file this test makes goes in one folder of its own, removed when the test ends
tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
import obs_mosaic as om  # noqa: E402

sys.argv = [sys.argv[0]]
OFFS = [(-380, -380), (380, -380), (0, 380)]
SCALE = {"blacks": {}, "white": 1, "gamma": 2.2}
COLOUR = ["RED", "GRN", "BL1"]
LOSSY = {"lost": 0.05, "lost_inside": 0.006}       # lines lost past MOVIE_LOST as a strip along an edge: patchy, not partial
ACROSS = {"lost": 0.15, "lost_inside": 0.12}         # lines lost across the picture (a comb): a movie holds it (lost_held)
HEAVY = {"lost": 0.3, "lost_inside": 0.005}          # a strip, but past MOVIE_HOLD_LOST: a movie holds it too
PARTIAL = {"lost": 0.6}
EMPTY = {"top": 20, "floor": 10}                     # nothing lit (empty)
UNPLACED = "unplaced"


def make_pass(name, seq, colour, grey, bad=None):
    """A synthetic mosaic movie: seq = [(filter, place)], bad = {frame: what its tile report has wrong}."""
    bad = bad or {}
    cache = tempfile.mkdtemp()
    frames = [(f"p{i}", f"N{1500000000 + i}_1", f, 1000.0 + 20 * i, 600, -OFFS[q][0], -OFFS[q][1], 1e6)
              for i, (f, q) in enumerate(seq)]
    u = {"key": ("SATURN", name, "N", 0), "frames": frames, "z": 1e6, "movie": False, "mosaic": True,
         "last": frames[-1][3], "place": [q for _, q in seq], "kind": "mosaic_movie", "repeats": 2}
    td = om._tiles(u, cache, SCALE)
    os.makedirs(td, exist_ok=True)
    for i, (f, q) in enumerate(seq):
        im = np.full((1024, 1024, 4), 255, np.uint8)
        im[..., :3] = {"CL1/CL2": 160, "RED": 170, "GRN": 130, "BL1": 90}[f]
        Image.fromarray(im).save(f"{td}/{i}.png")
        t = {"n": i, "id": frames[i][1], "filter": f, "t": frames[i][3], "offset": list(map(float, OFFS[q])),
             "box": [-512, -512, 1024, 1024]}
        if bad.get(i) == UNPLACED:
            t = {k: v for k, v in t.items() if k not in ("offset", "box")}
        elif i in bad:
            t.update(bad[i])
        json.dump(t, open(f"{td}/{i}.json", "w"))
    plan = {"key": list(u["key"]), "display_scale": SCALE, "angle": 0, "footprint": [-900, -900, 900, 900], "fixed": True,
            "view": [1800, 1800], "k": 1024 / 1800, "colour": colour, "grey": grey, "whole": False,
            "luminance": {"filters": [grey] + sorted({f for f, _ in seq} - {grey}), "gains": {}}}
    json.dump(plan, open(om.folder(u, cache) + "/" + om.PLAN_FILE, "w"))
    return u, cache


def worst_lag(u, cache, filters):
    """The most laps any place's drawn copy of a filter is behind the newest copy of it taken there (in colour, the
    newest lap whose whole set was taken there), over every frame of the pass, and the frames' layout names."""
    where, lap, worst, names = om.slots(u), om.lap_of(u), 0, []
    for n in range(len(u["frames"])):
        made = om.rolling_layout(u, n, cache)
        names.append(made[5] if made else None)
        if not made:
            continue
        drawn = {}
        for t in made[1]:
            if t["filter"] in filters and where[t["n"]] is not None:
                k = (where[t["n"]], t["filter"])
                drawn[k] = max(drawn.get(k, -1), t["n"])
        for (s, f), j in drawn.items():
            taken = [k for k in range(j + 1, n + 1) if where[k] == s and u["frames"][k][2] == f]
            if len(filters) > 1:
                # (a colour place waits for its lap's whole set by design: behind counts the laps whose every colour
                # filter has been taken there since, lines lost or not)
                took = {}
                for k in range(n + 1):
                    if where[k] == s and u["frames"][k][2] in filters:
                        took.setdefault(lap[k], set()).add(u["frames"][k][2])
                taken = [k for k in taken if took.get(lap[k]) == set(filters)]
            if taken:
                worst = max(worst, lap[taken[-1]] - lap[j])
    return worst, names


def old_rule():
    """The hold before _overdue: a context in which no copy is overdue."""
    class Old:
        def __enter__(self):
            self.keep = om._overdue
            om._overdue = lambda u, report: (lambda j: False)

        def __exit__(self, *a):
            om._overdue = self.keep
    return Old()


LAPS = 8
colour_seq = [(f, q) for _ in range(LAPS) for q in range(3) for f in COLOUR]
at = lambda lap, q, f: (lap - 1) * 9 + q * 3 + COLOUR.index(f)   # frame index of a lap's copy (laps from 1)

# ---------- 1. colour: place 2's GRN loses lines on every lap after the first ----------
bad = {at(lap, 2, "GRN"): LOSSY for lap in range(2, LAPS + 1)}
u, cache = make_pass("HALO", colour_seq, COLOUR, "RED", bad)
with old_rule():
    before, old_names = worst_lag(u, cache, COLOUR)
assert before == LAPS - 1, before   # (the bug: place 2 frozen on lap 1 to the end)
u, cache = make_pass("HALO", colour_seq, COLOUR, "RED", bad)
after, names = worst_lag(u, cache, COLOUR)
assert after <= 1, after
report = lambda j: om.tile(u, j, cache, SCALE)
# lap 2's lossy GRN still holds lap 1's whole set up (the hold is kept for one lap) ...
held = om.set_laps(u, at(2, 2, "BL1"), COLOUR, report)
assert sorted(j for (s, _), j in held.items() if s == om.slots(u)[at(1, 2, "RED")]) == [at(1, 2, f) for f in COLOUR], held
# ... and from lap 3 on the place shows its newest set, lossy GRN and all
for lap in range(3, LAPS + 1):
    held = om.set_laps(u, at(lap, 2, "BL1"), COLOUR, report)
    got = sorted(j for (s, _), j in held.items() if s == om.slots(u)[at(1, 2, "RED")])
    assert got == [at(lap, 2, f) for f in COLOUR], (lap, got)
# the frames before the overdue copy keep their names
first = at(3, 2, "GRN")
assert names[:first] == old_names[:first], [n for n, (a, b) in enumerate(zip(names, old_names)) if a != b][:5]
assert names[first:] != old_names[first:]
print(f"colour: place frozen {before} laps behind before, {after} after; ok")

# ---------- 1b. one filter: place 1 loses lines on every lap after the second ----------
grey_seq = [("CL1/CL2", q) for _ in range(LAPS) for q in range(3)]
bad = {(lap - 1) * 3 + 1: LOSSY for lap in range(3, LAPS + 1)}
with old_rule():
    u, cache = make_pass("GREY", grey_seq, None, "CL1/CL2", bad)
    before, _ = worst_lag(u, cache, ["CL1/CL2"])
u, cache = make_pass("GREY", grey_seq, None, "CL1/CL2", bad)
after, _ = worst_lag(u, cache, ["CL1/CL2"])
assert before == LAPS - 2 and after <= 1, (before, after)
print(f"one filter: {before} laps behind before, {after} after; ok")

# ---------- 2. partial, unplaced and empty copies still hold ----------
for kind, what in (("partial", PARTIAL), ("unplaced", UNPLACED), ("empty", EMPTY), ("across", ACROSS), ("heavy", HEAVY)):
    bad = {at(lap, 2, "GRN"): what for lap in range(2, LAPS + 1)}
    with old_rule():
        u, cache = make_pass("HOLD" + kind, colour_seq, COLOUR, "RED", bad)
        _, old = worst_lag(u, cache, COLOUR)
    u, cache = make_pass("HOLD" + kind, colour_seq, COLOUR, "RED", bad)
    _, new = worst_lag(u, cache, COLOUR)
    assert new == old, kind
    report = lambda j: om.tile(u, j, cache, SCALE)
    held = om.set_laps(u, len(colour_seq) - 1, COLOUR, report)
    assert held[(om.slots(u)[at(1, 2, "GRN")], "GRN")] == at(1, 2, "GRN"), (kind, held)
print("partial, unplaced, empty, lost-across and heavily lost copies hold as before; ok")

# ---------- 3. passes the rule does not change keep their pictures' names ----------
for name, bad in (("CLEAN", {}),
                  # a lossy copy here and there, each place's next lap fit again: held a lap, as before
                  ("SPOTTY", {at(2, 0, "GRN"): LOSSY, at(4, 1, "RED"): LOSSY, at(5, 2, "BL1"): LOSSY, at(6, 2, "BL1"): {"lost": 0.02}}),
                  # a place whose every copy of a filter lost lines, from the first: no fit copy is held up there, its
                  # newest is drawn where nothing else is, as before (024SA HALOSRCHF001's other four places' GRN)
                  ("LOSSY1", {at(lap, 1, "GRN"): LOSSY for lap in range(1, LAPS + 1)})):
    with old_rule():
        u, cache = make_pass(name, colour_seq, COLOUR, "RED", bad)
        _, old = worst_lag(u, cache, COLOUR)
    u, cache = make_pass(name, colour_seq, COLOUR, "RED", bad)
    lag, new = worst_lag(u, cache, COLOUR)
    assert new == old and lag <= 1, name
print("unaffected passes keep their names; ok")
print("all ok")
