"""The image benchmark's defect checks (bench_checks) on made-up pictures: each check fails on a picture with its
defect and passes on a clean one; the verdict rules (pass, fixed, known, REGRESSION); a regression fails the
benchmark's verdict, a known failure does not.
Run: python web/frames/test_bench_checks.py   (or python -m pytest web/frames/test_bench_checks.py)"""
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import image_bench  # noqa: E402

bc = image_bench.checks_module()


def disk(cx=128, cy=128, r=60, rgb=(150, 150, 150), size=256, halo=0.0, ghost=None):
    a = np.zeros((size, size, 4), np.uint8)
    a[..., 3] = 255
    yy, xx = np.mgrid[:size, :size]
    d = np.hypot(yy - cy, xx - cx)
    shade = 0.75 + 0.25 * np.cos(xx / 7.0)          # a little texture on the body
    for k in range(3):
        ch = np.where(d < r, rgb[k] * shade, 0.0)
        if halo:                                     # a black gap then a glow ring past the limb
            ch = ch + np.where((d > r + 5) & (d < r + 12), halo * rgb[k], 0.0)
        if ghost is not None:                        # a second, dimmer copy of the body moved by ghost
            gx, gy = ghost
            dg = np.hypot(yy - cy - gy, xx - cx - gx)
            ch = np.maximum(ch, np.where(dg < r, 0.4 * rgb[k], 0.0))
        a[..., k] = np.clip(ch, 0, 255)
    return a


def write(folder, pics, meta):
    os.makedirs(folder, exist_ok=True)
    for name, arr in pics.items():
        Image.fromarray(arr).save(os.path.join(folder, name), lossless=True, quality=100)
    json.dump(meta, open(os.path.join(folder, "meta.json"), "w"))
    return folder


def judge(folder, item, pics, meta=None):
    meta = meta or {"kind": item["kind"], "reports": {}}
    write(folder, pics, meta)
    return bc.judge(folder, item)


MOVIE = {"name": "m", "kind": "pass", "frame": "N1", "group": "plain", "watch": ""}
MOVIE_META = {"kind": "pass", "pass_kind": "movie", "mosaic": False, "reports": {}}


def test_repeat_frames(tmp_path):
    a, b, c = disk(120), disk(128), disk(136)
    frames = {"frame000.webp": a, "frame001.webp": a, "frame002.webp": b, "frame003.webp": c}
    # every frame played (a commit without movie_shown): frame001 repeats frame000
    r = judge(str(tmp_path / "x"), MOVIE, frames, MOVIE_META)["repeat_frames"]
    assert not r["ok"] and r["value"] == 1, r
    # the commit says frame001 is held (same key as frame000): not played again, no repeat
    meta = {**MOVIE_META, "collected": {"repeat_frames": {"rule": "movie_shown", "keys": ["k0", "k0", "k1", "k2"]}}}
    r = judge(str(tmp_path / "y"), MOVIE, frames, meta)["repeat_frames"]
    assert r["ok"] and r["value"] == 0, r
    # the commit says frame001 is another picture, but it is the same pixels: a repeat
    meta = {**MOVIE_META, "collected": {"repeat_frames": {"rule": "movie_shown", "keys": ["k0", "k9", "k1", "k2"]}}}
    r = judge(str(tmp_path / "z"), MOVIE, frames, meta)["repeat_frames"]
    assert not r["ok"], r


def test_odd_frame(tmp_path):
    good = {f"frame{j:03d}.webp": disk(100 + j) for j in range(7)}
    r = judge(str(tmp_path / "g"), MOVIE, good, MOVIE_META)["odd_frame"]
    assert r["ok"], r
    bad = dict(good)
    bad["frame003.webp"] = disk(103, ghost=(-40, 0))          # a doubled body in one frame
    r = judge(str(tmp_path / "b"), MOVIE, bad, MOVIE_META)["odd_frame"]
    assert not r["ok"] and r["where"] == "frame003.webp", r
    jump = dict(good)
    jump["frame003.webp"] = disk(60, 200, 30)                 # one frame of another place
    r = judge(str(tmp_path / "j"), MOVIE, jump, MOVIE_META)["odd_frame"]
    assert not r["ok"], r
    run = dict(good)
    for j in (3, 4):                                          # two odd frames in a row (Skathi 2011's veils)
        run[f"frame{j:03d}.webp"] = disk(60, 200, 30)
    r = judge(str(tmp_path / "r"), MOVIE, run, MOVIE_META)["odd_frame"]
    assert not r["ok"] and r["where"] in ("frame003.webp", "frame004.webp"), r


def test_gray_colour(tmp_path):
    item = {"name": "c", "kind": "composite", "frame": "N1", "group": "plain", "watch": ""}
    r = judge(str(tmp_path / "c"), item, {"composite.webp": disk(rgb=(180, 150, 110))})["gray_colour"]
    assert r["ok"], r
    meta = {"kind": "composite", "reports": {"composite.webp": {"grey": "not aligned"}}}
    r = judge(str(tmp_path / "g"), item, {"composite.webp": disk()}, meta)["gray_colour"]
    assert not r["ok"] and "not aligned" in r["detail"], r
    # a movie that should play in colour: two of three frames gray against max_gray 0.5
    mv = {**MOVIE, "checks": {"gray_colour": {"max_gray": 0.5}}}
    frames = {"frame000.webp": disk(rgb=(180, 150, 110)), "frame001.webp": disk(130), "frame002.webp": disk(140)}
    r = judge(str(tmp_path / "m"), mv, frames, MOVIE_META)["gray_colour"]
    assert not r["ok"] and abs(r["value"] - 2 / 3) < 0.01, r
    # a gray movie is not judged unless it asks
    assert "gray_colour" not in judge(str(tmp_path / "n"), MOVIE, frames, MOVIE_META)


def test_body_tint(tmp_path):
    item = {"name": "e", "kind": "still", "frame": "N1", "group": "plain", "watch": "", "checks": {"body_tint": {}}}
    r = judge(str(tmp_path / "o"), item, {"still.webp": disk(rgb=(190, 170, 131))})["body_tint"]   # [1.12, 1, 0.77]
    assert not r["ok"], r
    r = judge(str(tmp_path / "g"), item, {"still.webp": disk(rgb=(173, 170, 167))})["body_tint"]   # [1.02, 1, 0.98]
    assert r["ok"], r


def test_clipped_white(tmp_path):
    item = {"name": "w", "kind": "still", "frame": "N1", "group": "plain", "watch": "", "checks": {"clipped_white": {"max": 0.01}}}
    r = judge(str(tmp_path / "w"), item, {"still.webp": disk(rgb=(255, 255, 255))})["clipped_white"]
    assert not r["ok"], r
    r = judge(str(tmp_path / "g"), item, {"still.webp": disk(rgb=(200, 200, 200))})["clipped_white"]
    assert r["ok"], r


def test_limb_halo(tmp_path):
    item = {"name": "l", "kind": "still", "frame": "N1", "group": "plain", "watch": "", "checks": {"limb_halo": {}}}
    r = judge(str(tmp_path / "h"), item, {"still.webp": disk(r=50, halo=0.12)})["limb_halo"]
    assert not r["ok"], r
    r = judge(str(tmp_path / "g"), item, {"still.webp": disk(r=50)})["limb_halo"]
    assert r["ok"], r


def glow_disk(size=512, r=100, gap=6, width=40, amp=40, body=150):
    """A disk with a black gap past its limb, then a wide glow ring (the review's probe of limb_halo)."""
    a = np.zeros((size, size, 4), np.uint8)
    a[..., 3] = 255
    yy, xx = np.mgrid[:size, :size]
    d = np.hypot(yy - size / 2, xx - size / 2)
    v = np.where(d < r, body * (0.8 + 0.2 * np.cos(xx / 7.0)), 0.0)
    v = v + np.where((d > r + gap) & (d < r + gap + width), amp, 0.0)
    a[..., :3] = np.clip(v, 0, 255)[..., None]
    return a


def test_limb_halo_wide_glow(tmp_path):
    """A wide glow ring past the limb (40 px, faint or bright) fails or, lighting the sky so few rays are judged,
    is a regression against a clean base; it never passes."""
    item = {"name": "l", "kind": "still", "frame": "N1", "group": "plain", "watch": "", "checks": {"limb_halo": {}}}
    clean = judge(str(tmp_path / "c"), item, {"still.webp": glow_disk(amp=0)})["limb_halo"]
    assert clean["ok"] and clean["judged"] > 300, clean
    for amp in (40, 80):
        for width in (40, 120):   # (120 px: the glow reaches past the rays' far sky, so no ray is judged)
            r = judge(str(tmp_path / f"g{amp}{width}"), item, {"still.webp": glow_disk(amp=amp, width=width)})["limb_halo"]
            assert not r["ok"], (amp, width, r)
            assert bc.verdict("limb_halo", clean, r) == "REGRESSION", (amp, width, r)


def test_verdicts():
    ok, bad, worse = {"ok": True, "value": 0, "limit": 1}, {"ok": False, "value": 2, "limit": 1}, {"ok": False, "value": 9, "limit": 1}
    assert bc.verdict("odd_frame", ok, ok) == "pass"
    assert bc.verdict("odd_frame", bad, ok) == "fixed"
    assert bc.verdict("odd_frame", ok, bad) == "REGRESSION"
    assert bc.verdict("odd_frame", bad, bad) == "known"
    assert bc.verdict("odd_frame", bad, worse) == "REGRESSION"
    # broken, or nothing to judge, or far less judged on the candidate where the base was judged: a regression
    assert bc.verdict("odd_frame", ok, {"ok": False, "error": "x"}) == "REGRESSION"
    assert bc.verdict("odd_frame", {"ok": False, "error": "x"}, {"ok": False, "error": "x"}) == "error"
    assert bc.verdict("odd_frame", ok, {"ok": True, "value": None, "limit": 1}) == "REGRESSION"
    assert bc.verdict("odd_frame", {**ok, "judged": 400}, {**ok, "judged": 100}) == "REGRESSION"
    assert bc.verdict("odd_frame", {**ok, "judged": 400}, {**ok, "judged": 380}) == "pass"


def test_compare_fails_on_a_check_regression(tmp_path, monkeypatch=None):
    """A movie that starts repeating a frame fails the run, though nothing else is worse by measure; a defect on
    both sides (known) does not."""
    a, b = disk(120), disk(128)
    items = [{"name": "rep", "kind": "pass", "frame": "N1", "group": "plain", "watch": ""},
             {"name": "gray", "kind": "composite", "frame": "N2", "group": "plain", "watch": ""}]
    orig = image_bench.load_items
    image_bench.load_items = lambda path=None: items
    try:
        for side, rep in (("b", {"frame000.webp": a, "frame001.webp": b, "frame002.webp": disk(136)}),
                          ("c", {"frame000.webp": a, "frame001.webp": a, "frame002.webp": disk(136)})):
            root = str(tmp_path / side)
            write(os.path.join(root, "rep"), rep, {**MOVIE_META, "name": "rep"})
            write(os.path.join(root, "gray"), {"composite.webp": disk()}, {"kind": "composite", "reports": {}})
            json.dump({"commit": side * 40, "versions": {}, "resolved": {}, "built": ["rep", "gray"], "failed": {}, "seconds": 1},
                      open(os.path.join(root, "build.json"), "w"))
        s = image_bench.compare(str(tmp_path / "b"), str(tmp_path / "c"), str(tmp_path / "o"), set(), {"rep": "a frame moved"},
                                log=lambda m: None, procs=1)
        assert "rep: repeat_frames" in s["checks"]["regressions"], s["checks"]
        assert "gray: gray_colour" in s["checks"]["known"], s["checks"]
        assert s["verdict"] != "FAIL"          # explained by --notes
        s = image_bench.compare(str(tmp_path / "b"), str(tmp_path / "c"), str(tmp_path / "o2"), set(), {},
                                log=lambda m: None, procs=1)
        assert s["verdict"] == "FAIL" and any("repeat_frames" in f for f in s["fails"]), s["fails"]
        assert not any("gray_colour" in f for f in s["fails"])
    finally:
        image_bench.load_items = orig


def test_items_resolve():
    """Every item's named checks exist and a module's ITEMS do not collide with the list."""
    for it in image_bench.load_items():
        bc.checks_for(it, {"pass_kind": "movie"} if it["kind"] == "pass" else None)



def test_judged_set_moved_by_the_change():
    """full_banding judges the frames whose Processed sky is black; a change that lifts Processed's sky judges fewer of
    them, which alone is no regression (it was read as one: improvements flagged, review 11-22)"""
    from bench_checks import verdict, load
    load()
    base = {"value": 0.0, "ok": True, "limit": 1.0, "judged": 16}
    cand = {"value": 0.0, "ok": True, "limit": 1.0, "judged": 2}
    assert verdict("full_banding", base, cand) == "pass"
    assert verdict("limb_halo", {"value": 0.03, "ok": True, "limit": 0.08, "judged": 100},
                   {"value": 0.0, "ok": True, "limit": 0.08, "judged": 5}) == "REGRESSION"

def test_full_own_black(tmp_path):
    frames = {f"frame{j:03d}.webp": disk(100 + j) for j in range(4)}
    # 196SA COMPSIT003: tile 40's black 0.040 I/F over a sky track of 0.0029, the rings under it in Full
    meta = {**MOVIE_META, "collected": {"full_own_black": {"tiles": [[40, 13.9], [41, 1.4]], "of": 72}}}
    r = judge(str(tmp_path / "x"), MOVIE, frames, meta)["full_own_black"]
    assert not r["ok"] and r["where"] == "tile 40", r
    meta = {**MOVIE_META, "collected": {"full_own_black": {"tiles": [[41, 1.4]], "of": 72}}}
    r = judge(str(tmp_path / "y"), MOVIE, frames, meta)["full_own_black"]
    assert r["ok"], r


def test_scene_checks(tmp_path):
    # (049IA ORSHIRES001: stills well lit, the movie's frames a near-black strip on the pass's one white)
    dim, lit = disk(rgb=(30, 30, 30)), disk(rgb=(170, 170, 170))
    stills = {f"frame{j:03d}.webp": {"still": [150.0, 200.0]} for j in range(4)}
    got = {"kind": "movie", "frames": stills, "scale": None, "gamma": 2.2}
    frames = {f"frame{j:03d}.webp": dim for j in range(3)}
    frames["frame003.webp"] = lit
    r = judge(str(tmp_path / "a"), MOVIE, frames, {**MOVIE_META, "collected": {"scene_dark": got}})
    assert not r["scene_dark"]["ok"] and r["scene_dark"]["value"] == 0.75, r["scene_dark"]
    assert r["scene_bright"]["ok"] and "scene_step" not in r, r
    # (as bright as their stills: none dark; a night side, dim as a still too, is never asked to be bright)
    r = judge(str(tmp_path / "b"), MOVIE, {k: lit for k in frames}, {**MOVIE_META, "collected": {"scene_dark": got}})
    assert r["scene_dark"]["ok"] and r["scene_dark"]["value"] == 0.0, r["scene_dark"]
    night = {**got, "frames": {k: {"still": [20.0, 40.0]} for k in stills}}
    r = judge(str(tmp_path / "c"), MOVIE, {k: dim for k in frames}, {**MOVIE_META, "collected": {"scene_dark": night}})
    assert r["scene_dark"]["ok"] and r["scene_dark"]["value"] is None and r["scene_bright"]["ok"], r
    # (... and lifted far over its still is the other defect, taste call 31)
    r = judge(str(tmp_path / "d"), MOVIE, {k: lit for k in frames}, {**MOVIE_META, "collected": {"scene_dark": night}})
    assert not r["scene_bright"]["ok"], r["scene_bright"]
    # (a mosaic as it builds: nothing in the picture so far over a dark grey)
    mos = {"kind": "mosaic", "frames": {"frame000.webp": {"still": [150.0, 200.0], "so_far": [25.0, 57.0]},
                                        "frame001.webp": {"still": [150.0, 200.0], "so_far": [70.0, 146.0]}}, "scale": [0.2, 1.0], "gamma": 1.5}
    item = {**MOVIE, "name": "mo"}
    meta = {"kind": "pass", "pass_kind": "mosaic", "mosaic": True, "reports": {}, "collected": {"scene_dark": mos}}
    r = judge(str(tmp_path / "h"), item, {"mosaic.webp": lit}, meta)
    assert not r["scene_dark"]["ok"] and r["scene_dark"]["value"] == 0.5, r["scene_dark"]
    # (pumping: its gain falling fivefold from one picture to the next, 2.9 times in display level on gamma 1.5)
    assert not r["scene_step"]["ok"] and r["scene_step"]["where"] == "frame 1", r["scene_step"]
    eased = {**mos, "scale": [0.6, 1.0]}
    r = judge(str(tmp_path / "i"), item, {"mosaic.webp": lit}, {**meta, "collected": {"scene_dark": eased}})
    assert not r["scene_step"]["ok"] and r["scene_step"]["value"] > 1.35, r["scene_step"]
    r = judge(str(tmp_path / "j"), item, {"mosaic.webp": lit}, {**meta, "collected": {"scene_dark": {**mos, "scale": [0.7, 1.0]}}})
    assert r["scene_step"]["ok"], r["scene_step"]


def test_pointing_jitter_judged_on_pairs_both_sides_match(tmp_path):
    from bench_checks import Pictures
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[0:256, 0:256].astype(np.float32)

    def frame(x, y, blank=False):
        r = np.hypot(xx - x, yy - y)
        g = np.clip((r < 30) * (150 + 60 * np.sin(xx / 4.0) * np.cos(yy / 5.0)) + rng.normal(0, 2, r.shape), 0, 255)
        g = g * 0 if blank else g
        return np.dstack([g, g, g, np.full_like(g, 255)]).astype(np.uint8)

    def movie(folder, places, blank=()):
        write(folder, {f"frame{i:03d}.webp": frame(x, y, i in blank) for i, (x, y) in enumerate(places)}, MOVIE_META)
        return Pictures(folder, MOVIE, MOVIE_META)
    n = 24
    # (a) the movies it was made for still fail: SPICE's scatter, judged alone and against a steady other side
    shaky = [(128.0 + rng.normal(0, 7), 128.0 + rng.normal(0, 7)) for _ in range(n)]
    still = [(128.0, 128.0)] * n
    bad, ok = movie(str(tmp_path / "shaky"), shaky), movie(str(tmp_path / "still"), still)
    assert not bc.CHECKS["pointing_jitter"](bad).ok
    assert not bc.CHECKS["pointing_jitter"](bad, other=ok).ok
    assert bc.CHECKS["pointing_jitter"](ok, other=bad).ok
    # (b) a view change one side matched (a jump of -8, 26 px between frames 6 and 7, steady after) and the other could
    # not (its frame 7 too dim to match): not counted against the side that matched it
    view = [(128.0, 128.0)] * 7 + [(120.0, 154.0)] * (n - 7)
    matched = movie(str(tmp_path / "matched"), view)
    unmatched = movie(str(tmp_path / "unmatched"), view, blank=(7,))
    alone = bc.CHECKS["pointing_jitter"](matched)
    paired = bc.CHECKS["pointing_jitter"](matched, other=unmatched)
    assert paired.ok and paired.value < 1.0, paired.as_dict()
    print("view change judged alone:", alone.detail, "| against a side that could not match it:", paired.detail)
    # and the benchmark hands each side the other's pictures (check_row)
    r = image_bench.check_row(MOVIE, str(tmp_path / "unmatched"), str(tmp_path / "matched"), MOVIE_META, MOVIE_META)
    assert r["pointing_jitter"]["verdict"] in ("pass", "fixed"), r["pointing_jitter"]


def test_centre_landed(tmp_path):
    """A picture reported centred whose body sits off the middle (PR 728: pushed off by twice its offset) fails; a
    centred crescent (its light all inside its disk wherever the sun is) passes; a picture not reported centred, a
    speck, or a body too big to fit are not judged."""
    still = {"name": "s", "kind": "still", "frame": "N1", "group": "plain", "watch": ""}

    def crescent(cx, cy, r=60):
        a = disk(cx, cy, r)
        yy, xx = np.mgrid[:256, :256]
        a[..., :3][np.hypot(yy - cy, xx - cx + 0.6 * r) < r] = 0      # its night side dark: a crescent on the right
        return a

    def run(name, pic, centred=True, body="TITAN", r=240.0):
        meta = {"kind": "still", "reports": {"still.webp": {"centred": centred, "ids": ["N1"]}},
                "collected": {"centre_landed": {"disks": {"N1": [body, r]}}}}
        return judge(str(tmp_path / name), still, {"still.webp": pic}, meta)["centre_landed"]

    ok = run("ok", crescent(128, 128))                 # 256 px of a 1024 px frame: a 240 px radius is 60 px here
    assert ok["ok"] and ok["value"] == 0.0, ok
    off = run("off", crescent(10, 230))                # pushed off by twice its offset: its disk about the middle is sky
    assert not off["ok"] and off["value"] > off["limit"], off
    busy = disk(128, 128, 40, rgb=(60, 60, 60))        # a dim moon over a bright Saturn filling the rest of the frame
    busy[..., :3][np.hypot(*np.mgrid[:256, :256] - 128) > 45] = 230
    assert run("busy", busy, r=160.0)["ok"]            # light elsewhere raises no alarm
    assert run("asis", crescent(10, 230), centred=False)["value"] is None       # not centred: not judged
    assert run("speck", crescent(10, 230, 2), r=8.0)["value"] is None            # a speck
    assert run("big", crescent(10, 230), r=600.0)["value"] is None              # a body bigger than the picture
    # Saturn with its rings, centred
    rings = disk(128, 128, 40)
    rings[118:138, 30:226, :3] = 120
    assert run("saturn", rings, body="SATURN", r=160.0)["ok"]

def test_pipeline_failures(tmp_path):
    # the 12-12 audit's defect: tiles left out of a published mosaic by a failure (a test server's empty frames folder)
    item = {"name": "f", "kind": "pass", "frame": "N1", "group": "plain", "watch": ""}
    left_out = [{"kind": "tile", "error": "FileNotFoundError: [Errno 2] No such file or directory: '/x/nodata/N1.lbl'",
                 "frames": ["N1"], "shown": "left out of its pass's mosaic and movie"}]
    pics = {"frame000.webp": disk()}
    meta = {"kind": "pass", "pass_kind": "mosaic", "mosaic": True, "reports": {}}
    r = judge(str(tmp_path / "bad"), item, pics, {**meta, "collected": {"pipeline_failures": left_out}})["pipeline_failures"]
    assert not r["ok"] and r["value"] == 1 and "tile x1" in r["detail"], r
    r = judge(str(tmp_path / "good"), item, pics, {**meta, "collected": {"pipeline_failures": []}})["pipeline_failures"]
    assert r["ok"] and r["value"] == 0, r
    # the collect hook keeps the failures recorded on the item's own frames only
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    import failures
    failures.record("tile", KeyError("box"), ["N1"], "left out")
    failures.record("tile", KeyError("box"), ["N9"], "left out")
    hook = bc.CHECKS["pipeline_failures"].collector
    ctx = type("Ctx", (), {"item": {"frame": "N1"}, "unit": {"frames": [("p", "N1")]}})()
    got = hook(ctx)
    assert [e["frames"] for e in got] == [["N1"]], got
def test_black_frames(tmp_path):
    # a black picture between pictures that show the scene fails (080RF's Saturn frames drawn black); a held frame
    # playing the picture before it, a speck's light curve and a movie going dark to its end pass
    black = disk(r=1, rgb=(0, 0, 0))
    lit = [disk(120 + 4 * j) for j in range(5)]
    frames = {"frame000.webp": lit[0], "frame001.webp": black, "frame002.webp": black, "frame003.webp": lit[3]}
    r = judge(str(tmp_path / "a"), MOVIE, frames, MOVIE_META)["black_frames"]
    assert not r["ok"] and r["value"] == 2, r
    frames = {"frame000.webp": lit[0], "frame001.webp": lit[1], "frame002.webp": lit[2], "frame003.webp": lit[3]}
    r = judge(str(tmp_path / "b"), MOVIE, frames, MOVIE_META)["black_frames"]
    assert r["ok"] and r["value"] == 0, r
    speck = [disk(128 + j, r=2, rgb=(200, 200, 200)) for j in range(4)]
    frames = {"frame000.webp": speck[0], "frame001.webp": black, "frame002.webp": speck[2], "frame003.webp": speck[3]}
    r = judge(str(tmp_path / "c"), MOVIE, frames, MOVIE_META)["black_frames"]
    assert r["ok"], r
    frames = {"frame000.webp": lit[0], "frame001.webp": lit[1], "frame002.webp": black, "frame003.webp": black}
    r = judge(str(tmp_path / "d"), MOVIE, frames, MOVIE_META)["black_frames"]
    assert r["ok"], r
    # a black picture between flat gray squares (the Io eclipse movies' empty colour frames) is no black among the scene
    gray = np.zeros((256, 256, 4), np.uint8)
    gray[..., :3], gray[..., 3] = 41, 255
    frames = {"frame000.webp": gray, "frame001.webp": black, "frame002.webp": gray}
    r = judge(str(tmp_path / "e"), MOVIE, frames, MOVIE_META)["black_frames"]
    assert r["ok"], r




def test_kind_steady(tmp_path):
    # (007RI AZSCNLOPH001 N_1 12-12: a held movie judged quietly, a mosaic while another thread swapped kernels)
    pics = {f"frame{j:03d}.webp": disk() for j in range(3)}
    quiet = [[0, None, 266], [1, "movie", 7]]
    got = {"quiet": quiet, "busy": [[0, None, 266], [1, "mosaic", 7]], "loads": 40}
    r = judge(str(tmp_path / "a"), MOVIE, pics, {**MOVIE_META, "collected": {"kind_steady": got}})
    assert not r["kind_steady"]["ok"] and r["kind_steady"]["value"] == 1, r["kind_steady"]
    got = {"quiet": quiet, "busy": quiet, "loads": 40}
    r = judge(str(tmp_path / "b"), MOVIE, pics, {**MOVIE_META, "collected": {"kind_steady": got}})
    assert r["kind_steady"]["ok"] and r["kind_steady"]["value"] == 0, r["kind_steady"]


if __name__ == "__main__":
    import pathlib
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            with tempfile.TemporaryDirectory() as d:
                args = [pathlib.Path(d)] if fn.__code__.co_argcount else []
                fn(*args)
            n += 1
            print("ok", name)
    print(f"{n} tests passed")
