"""No black pictures in movies (blank-movie-frames thread, 2026-12-10):

1. A small moon's movie frame that Saturn or the rings fill behind it (no dark sky, the body small) keeps the pass's
   black: the frame is real light, not a stray-light veil. obs_mosaic.tile_scale's black_of took Saturn's cloud tops for
   a veil round Prometheus and set the frame's black over them (080RF FRSTRCHAN001, 2008-08-09: 13 frames at 0.076 I/F
   drawn on a black of 0.081 under a white of 0.079, all black). A real veil (faint stray light round a speck) still
   takes its own black.
2. A movie frame that draws nothing (its tile's "drawn" share under DARK_DRAWN) between frames of its filter that show
   the scene, past a run of such frames, is not shown (dark_frame, unfit): the frame before it holds, as for an empty
   frame, unless it draws its small moon (disk_lit). A speck's light curve (every frame draws little) and a filter that goes dark and stays dark (an eclipse) play.
Synthetic I/F and tile reports. Run: python web/test_blank_movie_frames.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import numpy as np
import obs_mosaic as om  # noqa: E402

rng = np.random.default_rng(7)
N = 1024
yy, xx = np.mgrid[:N, :N].astype(np.float32)
disk = (512.0, 512.0, 6.0)   # a small moon a few pixels across in the middle of the frame
scale = {"blacks": {"CL1/CL2": 2.3e-4}, "white": 0.079, "gamma": 3.0, "sky_tops": {"CL1/CL2": 1e-4}}

# 1. Saturn's cloud tops over the whole frame behind the moon: bright everywhere, no dark sky
saturn = (0.07 + 0.004 * np.sin(yy / 41.0) + 0.002 * np.cos(xx / 29.0) + rng.normal(0, 3e-4, (N, N))).astype(np.float32)
black_of = om.tile_scale(scale, "CL1/CL2", True, None, disk, False).get("black_of")
assert black_of is not None
assert black_of(saturn) is None, black_of(saturn)
# ... a stray-light veil round the moon (faint, smooth, brighter on one side, no dark sky either) still takes its own
# black over the veil, as before
veil = (4e-4 + 6e-4 * xx / N + rng.normal(0, 2e-5, (N, N))).astype(np.float32)
veil[506:518, 506:518] += 0.02
got = black_of(veil)
assert got is not None and got["black"] > scale["blacks"]["CL1/CL2"], got
# ... and a noisy floor as high in I/F as Saturn's clouds but only a few times its noise (a UV1 frame's, Mimas 2004
# N1466584663_1: 0.017 I/F at 7 times its pixel noise) is a veil too (LIT_SNR), not real light
noisy = (0.017 + rng.normal(0, 2.4e-3, (N, N))).astype(np.float32)
noisy[506:518, 506:518] += 0.2
got = black_of(noisy)
assert got is not None and got["black"] > 0.01, got
print("Saturn behind a small moon keeps the pass's black; a stray-light veil and a noisy floor still take their own; ok")

# 2. dark_frame
fr = lambda fs: [(None, f"N{i}", f, float(i), None, 0, 0, 1) for i, f in enumerate(fs)]
placed = {"offset": [0, 0], "box": [-500, -500, 1000, 1000]}
d = lambda share: {**placed, "drawn": share}
# 080RF's run: frames lit 9% and 7% either side of a run of black ones; the run is held, its ends too
frames = fr(["CL1/CL2"] * 7)
tiles = [d(0.30), d(0.09), d(0.0), d(0.0002), d(0.0), d(0.07), d(0.40)]
tile_of = lambda j: tiles[j]
assert [om.dark_frame(frames, n, tile_of) for n in range(7)] == [False, False, True, True, True, False, False]
assert all(om.unfit(frames, n, tile_of) for n in (2, 3, 4)) and not om.unfit(frames, 1, tile_of)
# held: each plays the last frame before it that shows the scene
whole = om.holds(tile_of, lambda j: om.unfit(frames, j, tile_of))
assert [om.held_of([f[2] for f in frames], n, lambda j: om.unfit(frames, j, tile_of), whole) for n in range(7)] == \
    [0, 1, 1, 1, 1, 5, 6]
# a speck's light curve: every frame draws little, the black ones between specks too are what the camera saw
tiles = [d(0.0004), d(0.0), d(0.0006), d(0.0), d(0.0005), d(0.0), d(0.0004)]
assert not any(om.dark_frame(frames, n, tile_of) for n in range(7))
# an eclipse: lit, then dark to the end of the movie (Europa into Jupiter's shadow): plays
tiles = [d(0.2), d(0.15), d(0.0), d(0.0), d(0.0), d(0.0), d(0.0)]
assert not any(om.dark_frame(frames, n, tile_of) for n in range(7))
# frames of other filters are no measure: a black RED frame between lit CL frames, with no RED frame showing, plays
frames = fr(["CL1/CL2", "RED", "CL1/CL2", "RED", "CL1/CL2"])
tiles = [d(0.3), d(0.0), d(0.3), d(0.0), d(0.3)]
assert not any(om.dark_frame(frames, n, tile_of) for n in range(5))
# a frame that draws its small moon shows the scene, however little else it draws (ry-methone12's 1 s frame029:
# Methone on black between 10 s frames whose sky noise is drawn): plays
frames = fr(["CL1/CL2"] * 3)
tiles = [d(0.3), d(0.0006), d(0.5)]
assert om.dark_frame(frames, 1, tile_of)
tiles = [d(0.3), {**d(0.0006), "disk_lit": True}, d(0.5)]
assert not om.dark_frame(frames, 1, tile_of)
# a black frame between flat gray squares of its filter (the Io eclipse's empty colour frames, sky 41 spread 4) plays:
# holding it to the gray square only shows a second gray square
g = {**d(1.0), "sky": 41, "sky_spread": 4}
tiles = [g, d(0.0001), g]
assert not om.dark_frame(frames, 1, tile_of)
tiles = [{**d(0.3), "sky": 0, "sky_spread": 0}, d(0.0001), {**d(0.5), "sky": 60, "sky_spread": 80}]
assert om.dark_frame(frames, 1, tile_of)
# a report made before "drawn" was kept is never dark
tiles = [d(0.3), dict(placed), d(0.3)]
assert not om.dark_frame(frames, 1, tile_of)
print("a black frame between frames of its filter that show the scene is held; light curves and eclipses play; ok")
