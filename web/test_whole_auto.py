"""Mosaic movie frames: Automatic (the default, Sam 12-07): a mosaic movie of at least WHOLE_LAPS laps whose laps take
WHOLE_LAP_S or more plays as Whole mosaics, the others roll (obs_mosaic.whole_auto, plays_whole).

1. The rule, and its twin in the page (settings.html window.cassiniWholeAuto), run in node on the same cases: they
   agree.
2. plays_whole on synthetic passes: a hexagon-like pass (four places, ~38 min laps, many laps) goes whole; a quick ring
   or plume movie (a few minutes a lap) and a pass of two laps roll; a frame in no mosaic movie is None.
3. export.options whole=auto keeps the film's other settings; export._whole_laps picks per pass, so the plan keeps only
   the lap ends of a long-lap pass and every frame of a quick one.
4. The setting: Automatic is the default, Rolling and Whole mosaics stay choices, and a value saved at the old default
   (rolling) follows the new one (was).
Run: python web/test_whole_auto.py"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
import obs_mosaic as om  # noqa: E402

SETTINGS = open(os.path.join(HERE, "cassini-os", "src", "settings.html")).read()

# ---------- 1. the rule and its page twin agree ----------
CASES = [(0, 0), (1, 1e5), (2, 1e5), (3, 1799), (3, 1800), (3, 1801), (4, 2399), (4, 2400), (26, 26 * 2280),
         (9, 9 * 598), (9, 9 * 600), (13, 13 * 180), (16, 16 * 2280), (2, 2 * 5000)]
py = [om.whole_auto(r, s) for r, s in CASES]
assert py[:3] == [False, False, False] and py[3:6] == [False, True, True] and py[6:8] == [False, True], py
m = re.search(r"window\.cassiniWholeAuto = (\([^)]*\) => [^;]+);", SETTINGS)
assert m, "settings.html: window.cassiniWholeAuto not found"
node = shutil.which("node")
if node:
    js = subprocess.run([node, "-e", f"const f = {m.group(1)}; console.log(JSON.stringify({json.dumps(CASES)}.map(([r, s]) => f(r, s))))"],
                        capture_output=True, text=True, check=True).stdout
    assert json.loads(js) == py, (json.loads(js), py)
    print("rule: page and server agree on", len(CASES), "cases; ok")
else:
    print("rule: node not found, page twin not run (the server's rule checked)")

# ---------- 2. per pass ----------


def unit(key, places, filters, gap, repeats):
    fr = [(f"p{i}", f"N{1500000000 + 1000 * key[3] + i}_1", f, 1000.0 + gap * i, 600, 0, 0, 1e6) for i, f in enumerate(filters)]
    return {"key": key, "frames": fr, "place": places, "kind": "mosaic_movie", "repeats": repeats,
            "mosaic": True, "movie": False, "jump_frac": 1.0}


F = ["CB2", "MT2", "MT3", "CB3"]
# the hexagon: four places, four filters, a lap every ~38 min (frames ~142 s apart), 17 laps
hexagon = unit(("SATURN", "HEX", "W", 0), [p for _ in range(17) for p in range(4) for _f in F], F * 68, 142.5, 17)
# a ring movie: three places, a lap every ~3 min, 20 laps
ring = unit(("JUPITER", "RMOV", "N", 1), [p for _ in range(20) for p in range(3)], ["CL1/CL2"] * 60, 60, 20)
# two laps of long ones: Whole would show two pictures
two = unit(("SATURN", "NPOLMAP", "W", 2), [p for _ in range(2) for p in range(4)], ["CB2"] * 8, 900, 2)
passes = [hexagon, ring, two]
by_id = {f[1]: (u, n) for u in passes for n, f in enumerate(u["frames"])}
om.unit_of = lambda fid: by_id.get(fid)
assert om.plays_whole(hexagon["frames"][5][1]) is True
assert om.plays_whole(ring["frames"][5][1]) is False
assert om.plays_whole(two["frames"][0][1]) is False
assert om.plays_whole("N1_1") is None
print("per pass: hexagon whole, ring movie and two-lap pass rolling; ok")

# ---------- 3. the film's plan ----------
import export  # noqa: E402
base = {"from": ["2016-09-09T00:00"], "until": ["2016-09-10T00:00"]}
assert "whole" not in export.options(base)["movie"]
opt = export.options({**base, "whole": ["auto"], "fade": ["40"]})["movie"]
assert opt["whole"] == "auto" and opt["fade"] == 40, opt   # (a rolling pass keeps its fade)
assert export.options({**base, "whole": ["1"]})["movie"]["whole"] is True
assert export._whole_laps(opt, hexagon["frames"][3][1]) and not export._whole_laps(opt, ring["frames"][3][1])
assert export._whole_laps({"whole": True}, ring["frames"][3][1]) and not export._whole_laps({}, hexagon["frames"][3][1])
print("film plan: whole=auto per pass; ok")

# ---------- 4. the setting ----------
d = re.search(r'D\(\{ key: "movies\.mosaicFrames".*?\}\);', SETTINGS, re.S).group(0)
assert 'value: "auto"' in d and 'was: ["rolling"]' in d, d[:200]
assert '["auto", "Automatic"]' in d and '["rolling", "Rolling"]' in d and '["whole", "Whole mosaics"]' in d
# every reader of the choice takes Automatic as the default when nothing is saved
SRC = os.path.join(HERE, "cassini-os", "src")
for name in os.listdir(SRC):
    if name.endswith(".html"):
        text = open(os.path.join(SRC, name)).read()
        assert 'opt("movies.mosaicFrames", "rolling")' not in text, name
print("setting: Automatic by default, Rolling and Whole kept, old default followed; ok")
print("all ok")
