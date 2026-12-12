#!/usr/bin/env python3
"""The film's one color mix never remakes a true color set (web/frames/export.py plan's mix and set_tries), on the two
films that came out gray: python web/frames/test_film_mix.py

- Jupiter NAC, Oct-Nov 2000, Full color only: the 2x2 ATM mosaics' false CB2/BL1/UV1 sets outnumber the true
  CB1/GRN/BL1 sets, and 363 of the 364 true sets were remade into CB2/BL1/UV1, pictures the cache never held (gray
  stand-ins in the film).
- Saturn NAC approach, Apr 2004, Full color only: each APPRMOV pass's one RED/GRN/BL1 set was remade into the film's
  CB1/GRN/BL1 the same way.
A remade (false) set keeps the set as made as its next color try. How the server plays each pass is set here (a
still), as test_movie_audit does."""
import os
import sys
from urllib.parse import parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export  # noqa: E402
import reel  # noqa: E402

idx, sets = reel.load_index()
row = {i: q for q, i in enumerate(idx["id"].tolist())}
JUPITER = "from=2000-10-01T00:00:00&until=2000-12-01T00:00:00&cams=N&targets=JUPITER&pictures=color"
SATURN = "from=2004-04-02T00:00:00&until=2004-06-30T23:59:00&cams=N&targets=SATURN&pictures=color"


def plan(q):
    export.pass_kind = lambda fid: None
    export._pass_of = lambda fid: None
    return export.plan(export.options(parse_qs(q)))["pictures"]


def colours(e):
    return [a for k, a in e["try"] if k == "color"]


def own(e):
    return [idx["id"][q] for q in sets[int(idx["set"][row[e["id"]]])]["use"]]


def check(q, least):
    pics = [e for e in plan(q) if colours(e)]
    true = [e for e in pics if e.get("set") == "true"]
    assert len(true) >= least, (q, len(true))
    # a true set is its own picture, and its only color try
    for e in true:
        assert colours(e) == [own(e)], (e["id"], colours(e), own(e))
    # any set remade into the film's mix keeps its own picture as the next try
    for e in pics:
        c = colours(e)
        assert c[-1] == own(e), (e["id"], c)
        assert len(c) == 1 or c[0] != c[1]
    return pics


def test_jupiter_true_sets_kept():
    pics = check(JUPITER, 300)
    f = lambda e: tuple(idx["filter2"][row[i]] if idx["filter1"][row[i]] == "CL1" else idx["filter1"][row[i]] for i in colours(e)[0])
    assert {f(e) for e in pics if e.get("set") == "true"} == {("CB1", "GRN", "BL1")}


def test_saturn_approach_rgb_sets_kept():
    pics = check(SATURN, 300)
    # the APPRMOV passes' RED/GRN/BL1 sets play in their own filters
    rgb = [e for e in pics if e.get("set") == "true" and "APPRMOV" in e["obs"] and idx["filter1"][row[colours(e)[0][0]]] == "RED"]
    assert len(rgb) >= 10, len(rgb)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
