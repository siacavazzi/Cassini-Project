"""A movie frame's sky is taken as whole codes (tile_scale's black_of median rule) only when its pixel steps are mostly
0, as an 8-bit frame's are. 196SA COMPSIT003's BL1 frames, calibrated from 12-bit originals (0.003% of steps 0), had
Saturn's faint rings in their dark-sky mask; the median rule's spread to SKY_SPREAD took the rings for sky and set
black at 0.040 I/F over a sky of 0.0012, and the rings went black in Full while Processed and Color kept them.
Run: python web/test_movie_whole_codes.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import numpy as np  # noqa: E402
import obs_mosaic as om  # noqa: E402

SCALE = {"blacks": {"BL1": 0.0012}, "white": 0.75, "gamma": 1.5, "sky_tops": {"BL1": 0.0007}}


def frame(whole_codes, rings=True, seed=0):
    rng = np.random.default_rng(seed)
    S = 1024
    yy, xx = np.mgrid[:S, :S]
    if whole_codes:
        sky = 0.0012 + 0.0005 * rng.integers(0, 3, (S // 16, S // 16)).repeat(16, 0).repeat(16, 1)   # whole codes in blocks
    else:
        sky = 0.0012 + 0.0003 * rng.standard_normal((S, S))     # a sky calibrated from 12 bits: no two pixels alike
    q = sky.copy()
    limb = np.hypot(xx + 200, yy - 100) < 700                   # Saturn's lit crescent
    q = np.where(limb, 0.9, q)
    # the rings over most of the sky, from a faint outer edge (0.002 I/F, as dark as the sky's upper half) in to their
    # brighter parts (0.04), ringlets in them: a dark-sky mask under 5% of the limb takes in all but the brightest
    rings = (yy > 380) & ~limb & rings
    ramp = np.clip((yy - 380) / 640.0, 0, 1)
    q = np.where(rings, 0.002 + 0.038 * ramp ** 2 * (0.6 + 0.4 * np.sin(xx / 7.0) ** 2), q)
    return q.astype(np.float32)


def test_rings_kept_on_a_continuous_sky():
    seen = {}
    got = om.tile_scale(SCALE, "BL1", own_sky=True, seen=seen)["black_of"](frame(False))
    black = got["black"] if got else SCALE["blacks"]["BL1"]
    assert black < 0.005 and not seen.get("whole_codes"), (black, seen)


def test_whole_code_sky_keeps_the_median_rule():
    # an 8-bit frame's sky in whole codes, nothing else in it but the body (089MI's GRN, Atlas's RED): the median rule
    seen = {}
    om.tile_scale(SCALE, "BL1", own_sky=True, seen=seen)["black_of"](frame(True, rings=False))
    assert seen.get("whole_codes"), seen


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
