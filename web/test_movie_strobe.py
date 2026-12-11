"""Movie strobing, pumping and panel flicker (spot check round 2, 2026-10-29), on the Mini's probe of the passes
(web/frames/strobe_probe.py):
- an over-exposed frame (most of it saturated) between frames of its filter that are not is held like a partial frame
  (obs_mosaic.unfit, held_of): 201RI DRNGMOV001 alternates 2 s frames (~17% saturated) with 8.2 s ones (~75%), whose
  rings drew as a flat slab lifted 4x by exposure normalization; a run of over-exposed frames plays as it is
- a frame saturated all over is never shown, and is left out of a mosaic (101SA SPOLEDYN001 W: flat panels dark or
  bright by exposure time, flickering lap to lap)
- a frame that can't be calibrated (8LSB) among frames that can is held (Phoebe 2004-06-12: UV3/IR3 flashed grey)
- round 3: a long exposure among short ones of its filter (007RI HIPHASE001's clear frames, ~9% saturated: the B ring
  a white band) is held; a frame saturated over half its lit part is over-exposed (011RI IMPACT003's clear frame); a
  pass's first frame held shows the first whole frame after it (010SA EUVFUV003, 011RI IMPACT003 opened white)
- a small body's frame lit all over by stray light (no dark sky) takes its own black from everything off the disk
  (tile_scale's disk), so the veil goes (Hati 182OT, Kiviuq 112OT); not a frame Saturn fills behind the moon, as
  bright as a sunlit surface (Pallene 139PL's 0.2 I/F was Saturn's clouds, drawn black: test_blank_movie_frames.py,
  so the veil here is faint stray light, 2e-3 I/F at most); a frame with dark sky, a plume
  movie's Enceladus (64 px) and a pass without a small body keep the rule they had; Earth from Saturn is one (fix
  plan PR 10: 195RI's stray-light veil drew gray, yellow and cyan frames with line bands); a moon of Saturn under a
  pixel is not (Daphnis 115RI: its A ring went under the veil's black)
Run: python web/test_movie_strobe.py"""
import json, os, sys, tempfile  # noqa: E401
import atexit, shutil  # noqa: E402
# every temporary folder and file this test makes goes in one folder of its own, removed when the test ends, passed
# or failed (test runs left GBs of folders in TMPDIR, and the Mini's boot drive filled, 2026-11-13)
tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import obs_mosaic as om  # noqa: E402
import color_image  # noqa: E402

placed = {"offset": [0.0, 0.0], "box": [0, 0, 8, 8]}


def fr(fs):
    return [(f"p{i}", f"N{1600000000 + i}_1", f, 1000.0 + 70 * i, 600, 0, 0, 1e6) for i, f in enumerate(fs)]


def shown(frames, tiles):
    tile_of = lambda j: tiles[j]
    return [om.held_of([f[2] for f in frames], n, lambda j: om.unfit(frames, j, tile_of),
                       lambda j: "offset" in tiles[j] and not om.unfit(frames, j, tile_of)) for n in range(len(frames))]


# ---- DRNGMOV001: short (sat ~0.17) and long (~0.75) frames of one filter, alternating
frames = fr(["CL1/CL2"] * 8)
tiles = [{**placed, "saturated": 0.17 if n % 2 == 0 else 0.75} for n in range(8)]
got = shown(frames, tiles)
assert got == [0, 0, 2, 2, 4, 4, 6, 6], got
print("alternating long exposures held:", got)

# ... a run of over-exposed frames (the camera's own view: a bright limb coming in) plays; one alone in it is held
tiles = [{**placed, "saturated": s} for s in (0.1, 0.1, 0.7, 0.7, 0.7, 0.1, 0.7, 0.1)]
got = shown(frames, tiles)
assert got == [0, 1, 2, 3, 4, 5, 5, 7], got
# ... other filters between do not count: the neighbours are the filter's own frames
frames2 = fr(["CL1/CL2", "GRN", "CL1/CL2", "GRN", "CL1/CL2"])
tiles2 = [{**placed, "saturated": s} for s in (0.1, 0.9, 0.8, 0.9, 0.1)]
got = shown(frames2, tiles2)
assert got == [0, 1, 0, 3, 4], got
# ... a pass over-exposed all through keeps its frames (nothing whole to hold)
assert shown(frames, [{**placed, "saturated": 0.8}] * 8) == list(range(8))
print("runs play, a lone over-exposed frame is held")

# ---- a long exposure among short ones of its filter (007RI HIPHASE001 W, round 3): its clear frames alternate
# short (unsaturated) and long (~9% saturated, the B ring a white band since #205) frames, under OVER_EXPOSED of the
# frame: the long ones are held, a frame saturated about as much as its neighbours plays
frames4 = fr(["VIO", "MT3", "CB3", "CL1/CL2", "CL1/CL2", "CL1/CL2", "CL1/CL2", "VIO", "CL1/CL2", "CL1/CL2", "CL1/CL2"])
sat4 = (0.0, 0.0, 0.0, 0.0, 0.09, 0.001, 0.09, 0.0, 0.0, 0.094, 0.0)
tiles4 = [{**placed, "saturated": s, "lit": 0.6} for s in sat4]
got = shown(frames4, tiles4)
assert got == [0, 1, 2, 3, 3, 5, 5, 7, 8, 8, 10], got
# ... not under OVER_LEAST, nor when a neighbour is saturated a third as much or more (a bright limb coming in)
tiles4b = [{**placed, "saturated": s, "lit": 0.6} for s in (0, 0, 0, 0.0, 0.04, 0.0, 0.09, 0, 0.04, 0.09, 0.0)]
assert shown(frames4, tiles4b) == list(range(11)), shown(frames4, tiles4b)
# ... nor a filter's only frame by the step alone (no frames of its own to compare)
assert not om.unfit(fr(["GRN", "CL1/CL2", "IR1"]), 1, lambda j: {**placed, "saturated": 0.2 * (j == 1), "lit": 0.9})
print("a long exposure among short ones is held:", got)

# ---- over-exposed where the frame is lit: 011RI IMPACT003 W's clear frame 0, a ring arc and Saturn over a third of
# the frame, most of it saturated (a white slab), then GRN and IR1; and the first frame shows the next whole one
frames5 = fr(["CL1/CL2", "GRN", "IR1"])
tiles5 = [{**placed, "saturated": 0.25, "lit": 0.35}, {**placed, "saturated": 0.03, "lit": 0.35}, {**placed, "lit": 0.3}]
assert om.over_exposed(tiles5[0]) and not om.over_exposed(tiles5[1])
assert not om.over_exposed({**placed, "saturated": 0.25}) and not om.over_exposed({**placed, "saturated": 0.03, "lit": 0.04})
got = shown(frames5, tiles5)
assert got == [1, 1, 2], got
# 010SA EUVFUV003 N: CB1 and MT1 in turn, the first of each taken long: each shows the next of its filter
frames6 = fr(["CB1", "MT1", "CB1", "MT1", "CB1", "MT1"])
tiles6 = [{**placed, "saturated": s, "lit": 0.4} for s in (0.07, 0.3, 0.0, 0.01, 0.0, 0.0)]
got = shown(frames6, tiles6)
assert got == [2, 3, 2, 3, 4, 5], got
print("an over-exposed first frame shows the next whole one:", got)

# ---- saturated all over: held whatever is round it
tiles = [{**placed, "saturated": s} for s in (0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 0.0)]
got = shown(frames, tiles)
assert got == [0, 0, 0, 0, 4, 5, 5, 7], got

# ---- 8LSB among calibrated frames: held; partial frames still are; untouched frames are not
frames3 = fr(["UV3", "UV3", "UV3", "GRN", "GRN"])
tiles3 = [{**placed, "calibrated": True}, {**placed, "calibrated": False}, {**placed, "calibrated": True, "lost": 0.7},
          {**placed, "calibrated": False}, {**placed}]
got = shown(frames3, tiles3)
assert got == [0, 0, 0, 0, 4], got   # (the first GRN frame has no GRN before it: the last whole frame of any filter)
assert shown(frames3[:1] + frames3[1:2], [{**placed, "calibrated": False}] * 2) == [0, 1]   # nothing whole: kept
assert not om.unfit(frames3, 0, lambda j: {"why": "not placed"}) and not om.unfit(frames3, 4, lambda j: tiles3[j])
print("8LSB and partial frames held")

# ---- a speck's pass (small_body on most frames) is not evened: its chain is flat
assert om._speck({"key": ("KIVIUQ", "O", "N", 0), "frames": [("p", "N1_1", "CL1", 0, 0, -30.0, -84.0, 9.4e6)] * 3})
assert not om._speck({"key": ("TITAN", "O", "N", 0), "frames": [("p", "N1_1", "CL1", 0, 0, 0.0, 0.0, 1e5)] * 3})
assert not om._speck({"key": ("KIVIUQ", "O", "N", 0), "frames": [("p", "N1_1", "CL1", 0, 0, 0, 0, 0)] * 3})

# ---- an over-exposed frame between frames saturated all over (held themselves) is no run: held too, when its
# filter's frames shown either side are not over-exposed (SPOLEDYN001 2009, W1609824382_1: 92% saturated between
# 100% and 99% ones, a white slab in a dark movie)
tiles7 = [{**placed, "saturated": s} for s in (0.0, 1.0, 0.92, 0.99, 0.0)]
assert shown(frames[:5], tiles7) == [0, 0, 0, 0, 4], shown(frames[:5], tiles7)
# ... and still plays inside a real run of over-exposed frames
tiles7b = [{**placed, "saturated": s} for s in (0.8, 1.0, 0.92, 0.99, 0.8)]
assert shown(frames[:5], tiles7b)[2] == 2, shown(frames[:5], tiles7b)
print("an over-exposed frame between frames saturated all over is held; ok")
# ... and the least saturated of a filter the pass over-exposed through is held as the rest of it is, not left to
# play alone, half white, and again in its neighbour's place (SPOLEDYN001 2009, W1609834686_1: a clear frame 39%
# saturated among clear frames 65-100% saturated, between well exposed BL1 frames)
frames8 = fr(["BL1", "CL1/CL2", "CL1/CL2", "CL1/CL2", "CL1/CL2", "BL1", "CL1/CL2", "CL1/CL2", "CL1/CL2", "CL1/CL2", "BL1"])
sat8 = (0.03, 1.0, 1.0, 0.99, 0.92, 0.0, 1.0, 1.0, 0.39, 0.65, 0.0)
got = shown(frames8, [{**placed, "saturated": s} for s in sat8])
assert got[8] != 8 and got[9] != 8 and all(sat8[g] < 0.05 for g in got), got
print("the least saturated frame of an over-exposed filter is held too:", got)
# ... but a bright limb coming into a dark frame plays, however much of its lit part is saturated (293EN ENCSET001
# 2017-09-13, Enceladus setting behind Saturn: clear frames 0-40% saturated, ~70% of their lit part; held on one frame)
sat9 = (0, .001, .003, .007, .013, .021, .03, .04, .053, .066, .082, .097, .116, .135, .155, .176, .199, .219, .239, .259, .277,
        .292, .307, .319, .331, .342, .352, .359, .366, .371, .377, .382, .385, .388, .391, .391, .393, .393, .394, .396, .397, .4)
lit9 = (.006, .009, .014, .021, .029, .038, .05, .063, .077, .092, .11, .127, .147, .168, .191, .211, .234, .254, .274, .293, .311,
        .33, .348, .364, .381, .397, .412, .427, .442, .455, .468, .479, .491, .501, .51, .519, .528, .537, .544, .553, .56, .566)
frames9 = fr(["CL1/CL2"] * len(sat9))
got = shown(frames9, [{**placed, "saturated": s, "lit": l} for s, l in zip(sat9, lit9)])
assert got == list(range(len(sat9))), got
print("a limb coming in plays every frame; ok")

# ---- the steady table's "partial" list (the page's heldOf) is unfit's
assert [m for m in range(8) if om.unfit(frames, m, lambda j: [{**placed, "saturated": 0.17 if n % 2 == 0 else 0.75}
                                                              for n in range(8)][j])] == [1, 3, 5, 7]

# ---- small bodies
u = {"key": ("PALLENE", "OBS", "N", 0)}
assert om.small_body(u, ("p", "N1_1", "CL1", 0, 0, 340.0, -100.0, 36683.0)) is not None          # 10 px
assert om.small_body({"key": ("ENCELADUS", "OBS", "N", 0)}, ("p", "N1_1", "CL1", 0, 0, -9, -577, 652309.0)) is None  # 64 px
assert om.small_body({"key": ("SATURN", "OBS", "N", 0)}, ("p", "N1_1", "CL1", 0, 0, 0, 0, 1.9e6)) is None
assert om.small_body({"key": ("S_RINGS", "OBS", "N", 0)}, ("p", "N1_1", "CL1", 0, 0, 0, 0, 1e6)) is None   # no disk
assert om.small_body(u, ("p", "N1_1", "CL1", 0, 0, 0, 0, 0)) is None                                     # no place
# Earth from Saturn (Day the Earth Smiled, N1752969273_1: 1.45e9 km) is a speck under a pixel, kept out of the
# filled scale, centring and the colour sets' rules (SPECKS, not RADIUS)
earth = om.small_body({"key": ("EARTH", "ISS_195RI_HIPHASEC001_VIMS", "N", 0)},
                      ("p", "N1752969273_1", "GRN", 0, 0, -10.5, -7.0, 1.4459e9))
assert earth is not None and earth[2] < 1, earth
assert "EARTH" not in om.FILL_RADIUS and "EARTH" not in om.RADIUS

rng = np.random.default_rng(3)


def veiled(level, x=340.0, y=-100.0):
    """A small moon's frame: faint stray light all over (no dark sky), a 10 px moon, a few stars."""
    iof = level * (1 + 0.1 * np.linspace(0, 1, 1024)[None, :]) + rng.normal(0, 0.004 * level, (1024, 1024))
    iof = iof.astype(np.float32)
    cy, cx = int(511.5 - y), int(511.5 - x)
    iof[cy - 8:cy + 8, cx - 8:cx + 8] = 3 * level       # the moon
    iof[rng.integers(0, 1024, 30), rng.integers(0, 1024, 30)] = 5 * level   # stars
    return iof


pal = {"blacks": {"CL1/CL2": 0.0012}, "white": 0.0011, "gamma": 3.0}
disk = (340.0, -100.0, 10.0)
before = om.tile_scale(pal, "CL1/CL2", True)
# no sky_tops: the pass's black, as before (a frame lit all over by a glow aside: test_movie_glow_sky.py)
assert "black_of" not in before or before["black_of"](veiled(0.002)) is None
black_of = om.tile_scale(pal, "CL1/CL2", True, disk=disk)["black_of"]
for level in (0.002, 0.0015):
    iof = veiled(level)
    got = black_of(iof)
    q = iof[::4, ::4]
    off = ~om._disk_mask(q.shape, iof.shape, *disk)
    assert got is not None and np.mean(q[off] > got["black"]) < 0.06, (level, got)      # the veil under black
    assert got["black"] < 3 * level                                                     # the moon over it
assert black_of(veiled(0.0007)) is None                               # never lowered: a dim frame keeps the pass's
# a frame with dark sky keeps the old rule (no fallback needed)
dark = np.full((1024, 1024), 0.001, np.float32) + rng.normal(0, 0.0002, (1024, 1024)).astype(np.float32)
dark[400:600, 400:600] = 0.5        # a body bright enough for the sky test to find the dark sky
kept = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 0.0005}}, "CL1/CL2", True)["black_of"](dark)
also = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 0.0005}}, "CL1/CL2", True, disk=disk)["black_of"](dark)
assert kept == also, (kept, also)
# without a small body (the plume movie's Enceladus) a veiled frame keeps the pass's black, as before
assert om.tile_scale({**pal, "sky_tops": {"CL1/CL2": 0.00001}}, "CL1/CL2", True)["black_of"](veiled(0.002)) is None
# a speck under a pixel (Earth from Saturn) whose veil fades to a dark corner: the dark corner is not its sky, the
# veil goes under black all the same (195RI N1752968916_1, N1752969019_1)
spk = (0.0, 0.0, 0.7)
iof = (2e-4 * (1 + 0.5 * np.linspace(0, 1, 1024)[None, :]) + rng.normal(0, 4e-6, (1024, 1024))).astype(np.float32)
iof[:, :200] = rng.normal(0, 2e-6, (1024, 200))           # the dark corner (a fifth of the frame)
iof[509:514, 509:514] = 0.02                               # Earth
got = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 1e-6}}, "CL1/CL2", True, disk=spk, speck=True)["black_of"](iof)
q = iof[::4, ::4]
assert got is not None and np.mean(q[~om._disk_mask(q.shape, iof.shape, *spk)] > got["black"]) < 0.06, got
assert got["black"] < 0.02                                 # Earth over it
# ... and the veil's 2 Hz line bands (one line in ten, here 5% brighter, as on 195RI's first colour set) go under black
# too: a round box mean spread a band over its neighbouring lines, and the bands rose over the black as thin lines
band = (2e-4 + rng.normal(0, 2e-6, (1024, 1024))).astype(np.float32)
rows = rng.choice(1024, 100, replace=False)
band[rows] *= 1.05
band[509:514, 509:514] = 0.02
got = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 1e-6}}, "CL1/CL2", True, disk=spk, speck=True)["black_of"](band)
lines = band[rows]
assert got is not None and np.mean(lines > got["black"]) < 0.02, (got, np.mean(lines > got["black"]))
assert got["black"] < 0.02                                 # Earth over it
# a moon of Saturn under a pixel (Daphnis 0.6 px, 115RI MNRNGSHAD004_PRIME N1627449306_1) is not a speck from beyond
# Saturn's system: its frame is the A ring, lit all over by real light, beside the dark sky past the ring's edge. The
# ring stays over black (with the speck's veil black, the whole ring went under it and the movie frame was black)
ring = (2e-3 * (1 + 0.2 * np.sin(np.linspace(0, 40, 1024)))[None, :] + rng.normal(0, 4e-6, (1024, 1024))).astype(np.float32)
ring[:, :400] = (8e-5 + rng.normal(0, 1e-6, (1024, 400))).astype(np.float32)   # the sky past the ring's edge
moon = (0.0, 0.0, 0.6)
got = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 1e-6}}, "CL1/CL2", True, disk=moon)["black_of"](ring)
assert got is None or np.mean(ring[:, 400:] > got["black"]) > 0.99, got
# (as Earth is: the same frame with speck=True takes the veil's black, over the ring)
got = om.tile_scale({**pal, "blacks": {"CL1/CL2": 0.0}, "sky_tops": {"CL1/CL2": 1e-6}}, "CL1/CL2", True, disk=moon, speck=True)["black_of"](ring)
assert got is not None and np.mean(ring[:, 400:] > got["black"]) < 0.1, got
print("small body: the stray-light veil under black, the moon over it; a moon under a pixel keeps its rings")

# ---- a mosaic leaves out a tile saturated all over; a movie keeps it (and holds it, unfit)
cache = tempfile.mkdtemp()
SCALE = {"blacks": {"CL1/CL2": 0.0}, "white": 1, "gamma": 3}
fm = fr(["CL1/CL2"] * 2)


def made(u, share):
    rep = {"frame_offset": [0.0, 0.0], "calibrated": True, "stacked": [1], **({"saturated_share": share} if share else {})}
    color_image.processed_frame = lambda *a, **k: (np.full((1024, 1024, 4), 200, np.uint8), None, dict(rep))
    base = os.path.join(cache, f"t{len(os.listdir(cache))}", "0")
    om._register = lambda *a, **k: None
    return om._tile_made(u, 0, cache, SCALE, base)


mos = {"key": ("SATURN", "SPOLEDYN", "W", 1), "frames": fm, "z": 1e6, "mosaic": True, "movie": False}
mov = {**mos, "mosaic": False, "movie": True}
assert "offset" not in made(mos, 1.0) and "saturated all over" in made(mos, 1.0)["why"]
assert "offset" in made(mos, 0.6) and made(mos, 0.6)["saturated"] == 0.6
t = made(mov, 1.0)
assert "offset" in t and t["saturated"] == 1.0
assert "saturated" not in made(mos, 0.0)
print("mosaic: a tile saturated all over left out; a movie keeps it (held)")
print("ok")
