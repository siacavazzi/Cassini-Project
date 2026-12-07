#!/usr/bin/env python3
"""A step of a movie frame's picture is answered from the one made last from the same pixels, never worked out again
(obs_mosaic._as_before: movie_frame's colour step and detail(), movie_webp's WebP). In a pass playing in colour the
frames of a filter cycle each show the same frame's picture in the same colour set, so movie_frame drew that picture
again for every one of them, and exposure_chain draws each tinted frame at two sizes in turn.

1. _as_before's rule, on made-up arrays: the same arrays, values and display model give a copy of what was made;
   one pixel, a type, a shape, a number, a setting or the display model changed and it is made anew; what is kept is
   a copy of the inputs and of the result, so neither the caller's arrays nor a returned picture changed after can
   change an answer; one result a picture size, REDRAWN of them, a thread's own, nothing over OUT a side.
2. A made-up pass that plays in colour (clear, RED, GRN, BL1 in cycles: a cycle's frames show its clear frame in the
   set's colour): every frame drawn with nothing kept (REDRAWN 0) and as now, plain, evened at gains under and over 1,
   as exposure_chain draws them (two sizes in turn, per_body off) and without detail(): the same pictures to the byte,
   the same reports, and the colour step worked out once a picture.
3. The same pass through movie_webp at both sizes a window plays, into two caches: every file the same to the byte.
Run: python web/test_movie_redrawn.py"""
import hashlib
import json
import os
import sys
import tempfile

# (main's own drawing: the movie look's views can differ frame to frame, so its reuse counts are not main's)
os.environ.setdefault("MOVIE_LOOK_VIEW", "main")
os.environ.setdefault("MOVIE_LOOK_SHARP", "main")
import threading
import atexit
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
# every temporary folder and file this test makes goes in one folder of its own, removed when the test ends
tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import calibration  # noqa: E402
import obs_mosaic as om  # noqa: E402

assert om.REDRAWN == 2, om.REDRAWN


def forget():
    om._redrawn.__dict__.clear()
    om._last_made.picture = None


# ---------- 1. the rule ----------
rng = np.random.default_rng(71)
made = []


def step(arrays, rest=(), name="t"):
    def make():
        made.append(name)
        return np.dstack([a for a in arrays if a is not None]).astype(np.uint8)[..., :4] + np.uint8(len(made))
    return om._as_before(name, make, arrays, rest)


a, b = (rng.integers(0, 256, (40, 50, 4), dtype=np.uint8) for _ in range(2))
first = step([a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}}))
assert len(made) == 1
again = step([a.copy(), b.copy(), None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}}))
assert len(made) == 1 and again is not first and again.dtype == first.dtype and np.array_equal(again, first)
# (a returned picture changed after, or the caller's arrays: the next answer is still what was made)
again[:] = 0
kept_a = a.copy()
a[3, 4, 1] ^= 1
assert np.array_equal(step([kept_a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})), first) and len(made) == 1
# one pixel, a type, a shape, None for an array, a number, a nested setting: each made anew
for arrays, rest in (([a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a.astype(np.int16), b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a.reshape(50, 40, 4), b.reshape(50, 40, 4), None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a, b, b[..., 0] > 9], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a, None, b], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a, b, None], ("x", 1.5000001, {"gamma": 2.2, "balance": {"RED": 1.0}})),
                     ([kept_a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.01}})),
                     ([kept_a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}, "chroma": 1.2}))):
    forget()
    step([kept_a, b, None], ("x", 1.5, {"gamma": 2.2, "balance": {"RED": 1.0}}))
    count = len(made)
    step(arrays, rest)
    assert len(made) == count + 1, (len(made), count, rest, [None if x is None else (x.shape, x.dtype) for x in arrays])
# (a setting changed in place after the call: what was kept is a copy of it)
forget()
setting = {"gamma": 2.2}
step([kept_a], (setting,))
setting["gamma"] = 3.0
count = len(made)
step([kept_a], ({"gamma": 2.2},))
assert len(made) == count
step([kept_a], (setting,))
assert len(made) == count + 1
# the display model: another look, colours or a step turned off is another picture
forget()
with calibration.looking("balanced"):
    step([kept_a])
    count = len(made)
    step([kept_a])
    assert len(made) == count
    with calibration.coloring("raw"):
        step([kept_a])
    with calibration.stepping("detail" if "detail" in calibration.STEPS else calibration.STEPS[0]):
        step([kept_a])
with calibration.looking("classic"):
    step([kept_a])
assert len(made) == count + 3, len(made) - count
# one result a picture size, REDRAWN sizes: two sizes in turn are each answered; the same size with other pixels
# takes the place of the one before; a third size lets the oldest go
forget()
small, big, third = kept_a[:10], kept_a, kept_a[:20]
for x in (small, big, small, big, small, big):
    step([x])
assert made[-6:].count("t") == 6 and len(made) == count + 3 + 2, len(made)
count = len(made)
step([b])            # (big's size, other pixels: big's place)
step([small])
assert len(made) == count + 1
step([big])
assert len(made) == count + 2
step([third])
step([big])
assert len(made) == count + 3
step([small])        # (let go when the third size came)
assert len(made) == count + 4
assert all(len(v) <= om.REDRAWN for v in om._redrawn.__dict__.values())
# steps are apart, and a thread has its own
forget()
step([kept_a], name="one")
step([kept_a], name="two")
count = len(made)
step([kept_a], name="one")
worker = threading.Thread(target=lambda: step([kept_a], name="one"))
worker.start()
worker.join()
assert len(made) == count + 1 and made[-1] == "one"
# bytes are given as they are; nothing over OUT a side is kept, and nothing at all with REDRAWN 0
forget()
data = [om._as_before("bytes", lambda: bytes(rng.integers(0, 256, 9, dtype=np.uint8)), [kept_a]) for _ in range(2)]
assert data[0] == data[1] and isinstance(data[1], bytes)
wide = np.zeros((1, om.OUT * om.OUT * 4 + 1), np.uint8)
count = len(made)
step([wide])
step([wide])
om.REDRAWN = 0
step([kept_a])
step([kept_a])
om.REDRAWN = 2
assert len(made) == count + 4 and "t" not in om._redrawn.__dict__
print("the rule: the same pixels, numbers and display model, and only those; ok")

# ---------- 2. a made-up pass that plays in colour ----------
cache = tempfile.mkdtemp()
scale = {"blacks": {}, "white": 1, "gamma": 2.2, "balance": {"RED": 1.0, "GRN": 1.2, "BL1": 1.5}, "filled": True}
cycle, N, SIDE = ["CL1/CL2", "RED", "GRN", "BL1"], 9, 1448
fr = [(f"p{i}", f"W{1500000000 + i}_1", cycle[i % 4], 1000.0 + 60 * i, 600, 0, 0, 1e6) for i in range(N)]
u = {"key": ("JUPITER", "OBS", "W", 0), "frames": fr, "z": 1e6, "movie": True, "mosaic": False, "last": 1400}
yy, xx = np.mgrid[:SIDE, :SIDE]


def pass_in(cache):
    d, TD = om.folder(u, cache), om._tiles(u, cache, scale)
    os.makedirs(TD, exist_ok=True)
    for i, (_, fid, f, t, *_r) in enumerate(fr):
        # a banded, limb-darkened disk, each cycle's a few px on and its bands turned; a clipped spot on the clear frames
        r = np.hypot(xx - SIDE / 2 - 3 * (i // 4), yy - SIDE / 2) / 420
        level = {"CL1/CL2": 170, "RED": 150, "GRN": 110, "BL1": 70}[f]
        body = level * (0.35 + 0.65 * np.sqrt(np.clip(1 - r * r, 0, 1))) * (1 + 0.08 * np.sin(yy / 23.0 + i // 4))
        if f == "CL1/CL2":
            body[np.hypot(xx - SIDE / 2 - 90, yy - SIDE / 2 + 60) < 30] = 255
        im = np.zeros((SIDE, SIDE, 4), np.uint8)
        im[..., 3] = 255
        im[..., :3] = np.where(r < 1, body.clip(0, 255), 0).astype(np.uint8)[..., None]
        Image.fromarray(im).save(f"{TD}/{i}.png")
        json.dump({"n": i, "id": fid, "filter": f, "t": t, "offset": [0.0, 0.0], "box": [-SIDE // 2, -SIDE // 2, SIDE, SIDE]},
                  open(f"{TD}/{i}.json", "w"))
    json.dump({"key": list(u["key"]), "display_scale": scale, "angle": 0, "footprint": [-SIDE // 2, -SIDE // 2, SIDE // 2, SIDE // 2],
               "fixed": True, "view": [SIDE, SIDE], "k": 1, "colour": ["RED", "GRN", "BL1"], "grey": "CL1/CL2", "whole": False},
              open(os.path.join(d, om.PLAN_FILE), "w"))


pass_in(cache)
om.movie_footprint = lambda u, cache, p=None: [-SIDE // 2, -SIDE // 2, SIDE // 2, SIDE // 2]
gains = {0: 0.8, 1: 0.8, 2: 0.9, 3: 1.25, 4: 1.25, 5: 1.0, 6: 0.8, 7: 0.8, 8: 0.8}
om.exposure_gains = lambda u, cache, p, exposure, colour, centre, steady: dict(gains)
counts = {}


def counted(name):
    make = getattr(om, name)

    def run(*args, **kwargs):
        counts[name] = counts.get(name, 0) + 1
        return make(*args, **kwargs)
    setattr(om, name, run)


for name in ("colour_picture", "tinted_frame", "detail"):
    counted(name)
OUT = 512
# (how each is asked: plain, evened, as exposure_chain draws a tinted frame, and before detail())
ways = [[dict(out=OUT)], [dict(out=OUT, exposure=8)], [dict(out=om.EXPOSURE_SIDE, per_body=False), dict(out=OUT, per_body=False)],
        [dict(out=OUT, sharpen=False)]]


def drawn(kept):
    om.REDRAWN = kept
    forget()
    counts.clear()
    out = []
    with calibration.looking("balanced"):
        for way in ways:
            for n in range(N):
                for how in way:
                    im, rep = om.movie_frame(u, n, cache, centre=False, **how)
                    out.append((np.asarray(im).copy(), rep, im.info.get("hdr")))
    om.REDRAWN = 2
    return out, dict(counts)


before, worked = drawn(0)
now, kept = drawn(2)
assert len(before) == len(now) == 5 * N
for (x, rep, m), (y, rep2, m2) in zip(before, now):
    assert x.shape == y.shape and x.dtype == y.dtype and np.array_equal(x, y), rep
    assert json.dumps(rep) == json.dumps(rep2), (rep, rep2)
    assert (m is None and m2 is None) or np.array_equal(m, m2)
shows = [(rep.get("held") or rep["id"], tuple(rep["ids"])) for _, rep, _ in before[:N]]
pictures = len(set(shows))
assert all(rep.get("tint") for _, rep, _ in before) and pictures < N and len({x.tobytes() for x, _, _ in before[:N]}) == pictures, shows
print("frames show", shows)
print("worked out with nothing kept", worked, "and as now", kept)
assert worked == {"colour_picture": 5 * N, "tinted_frame": 5 * N, "detail": 4 * N}, worked
# plain, as the chain draws them (each size) and before detail(): once a picture; evened: once a picture and gain
evened = len({(s, gains[n]) for n, s in enumerate(shows)})
assert kept["colour_picture"] == kept["tinted_frame"] == 4 * pictures + evened, (kept, pictures, evened)
assert kept["detail"] == 3 * pictures + evened, (kept, pictures, evened)
# another display model is another picture, and its own
om.REDRAWN = 2
with calibration.looking("balanced"):
    one = np.asarray(om.movie_frame(u, 1, cache, centre=False, out=OUT)[0]).copy()
    with calibration.coloring("raw"):
        pass_in(cache)    # (the raw style's pass has a folder of its own)
        om._last_made.picture = None
        counts.clear()
        raw = np.asarray(om.movie_frame(u, 1, cache, centre=False, out=OUT)[0]).copy()
    assert counts.get("colour_picture") == 1 and not np.array_equal(one, raw)
print("a pass playing in colour: the same pictures and reports, the colour step once a picture; ok")

# ---------- 3. through movie_webp, every file ----------
om.unit_of = lambda fid: (u, int(fid))


def files(kept):
    om.REDRAWN = kept
    forget()
    counts.clear()
    where = tempfile.mkdtemp()
    pass_in(where)
    with calibration.looking("balanced"):
        for n in range(5):
            for size in (1024, 512):
                data, rep = om.movie_webp(str(n), size, where, ahead=0, wait=True, centre=False)
                assert data and rep.get("tint"), rep
    om.REDRAWN = 2
    root = os.path.join(om.folder(u, where), om.MOVIE_DIR + om.look_tag(u))
    found = {}
    for path, _, names in os.walk(root):
        for name in names:
            with open(os.path.join(path, name), "rb") as fh:
                found[os.path.relpath(os.path.join(path, name), root)] = hashlib.sha256(fh.read()).hexdigest()
    return found, dict(counts)


webp = reel_webp = om.reel.save_webp
saved = []
om.reel.save_webp = lambda im, out, **kw: (saved.append(im.size), webp(im, out, **kw))[1]
before, worked = files(0)
encoded = len(saved)
now, kept = files(2)
assert len(before) >= 20 and before == now, sorted(set(before.items()) ^ set(now.items()))
assert encoded == 10 and len(saved) - encoded == 2 * len(set(shows[:5])), (encoded, len(saved), shows[:5])
assert kept["tinted_frame"] == len(set(shows[:5])) < worked["tinted_frame"] == 5, (kept, worked)
print(f"movie_webp: {len(before)} files the same to the byte, {len(saved) - encoded} WebPs encoded for {encoded}; ok")
print("ok")
