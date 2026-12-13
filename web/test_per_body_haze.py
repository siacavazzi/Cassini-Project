"""
color_image.per_body with Titan in front of another moon (130TI MUTUALEVE006: Titan before Dione, N1650468075_1).
Each body is aligned on its own and the nearer one drawn over the farther one's alignment; Titan's haze reaches past
its disk, and that ring was left on the far moon's alignment, so in the composite it came apart into a red copy and a
gray band (Sam 2026-12-10, the hype reel's Apr 2010 Titan). The ring is Titan's: it moves with Titan.

A synthetic set: a far small sharp disk ("DIONE") that moves 20 px a filter, and a near big soft disk ("TITAN") with a
haze ring past its disk (6 % of its radius, a different brightness in each filter) that moves 2 px a filter.
Checks: per_body lines up Titan's haze ring in every channel (each channel's ring over its own level matches the
reference's), as it lines up the disk, and keeps it in colour (not in the grey region). Main fails both: the ring
3.7 times its level apart, all of it grey.
Run: python web/test_per_body_haze.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np  # noqa: E402
import color_image as ci  # noqa: E402

N = 1024
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
NEAR = dict(x=470.0, y=560.0, r=230.0)    # Titan
FAR = dict(x=760.0, y=860.0, r=30.0)      # Dione, behind
NEAR_STEP, FAR_STEP = 2.0, 20.0
DRIFT = (3.0, -2.0)
DISK = [0.40, 0.30, 0.15]    # Titan's disk in each channel (orange)
HAZE = [0.10, 0.14, 0.30]    # its haze ring (blue)
RING = 0.06                  # of its radius past the disk


def frame(j):
    k = j - 1
    nx, ny = NEAR["x"] + k * (NEAR_STEP + DRIFT[0]), NEAR["y"] + k * DRIFT[1]
    fx, fy = FAR["x"] + k * (FAR_STEP + DRIFT[0]), FAR["y"] + k * DRIFT[1]
    d = np.hypot(xx - nx, yy - ny)
    disk = np.clip((NEAR["r"] - d) / 4.0 + 0.5, 0, 1)
    ring = np.clip(1 - (d - NEAR["r"]) / (RING * NEAR["r"]), 0, 1) * (d > NEAR["r"] - 2)
    # (some detail on the disk for its match)
    tex = 0.9 + 0.1 * np.sin((xx - nx) / 23.0) * np.cos((yy - ny) / 17.0)
    titan = disk * DISK[j] * tex + (1 - disk) * ring * HAZE[j]
    far = np.clip((FAR["r"] - np.hypot(xx - fx, yy - fy)) / 1.0 + 0.5, 0, 1) * 0.9
    cover = np.maximum(disk, ring > 0)
    return (titan + far * (1 - cover)).astype(np.float32)


chans = [frame(j) for j in range(3)]
guide = [np.repeat(np.clip(c / 0.9 * 255, 0, 255).astype(np.uint8)[..., None], 3, axis=2) for c in chans]
masks = [np.ones((N, N), bool) for _ in range(3)]
ref = 1


class Lbl:
    def __init__(self, j):
        self.j = j
        self.info = {"TARGET_NAME": "TITAN", "INSTRUMENT_ID": "ISSNA"}


def bodies(lbl, off=(3.0, -2.0)):
    k = lbl.j - 1
    return [("TITAN", NEAR["x"] + k * NEAR_STEP + off[0], NEAR["y"] + off[1], NEAR["r"], 1.29e6),
            ("DIONE", FAR["x"] + k * FAR_STEP + off[0], FAR["y"] + off[1], FAR["r"], 1.62e6)]


ci._frame_bodies = bodies
got = ci.per_body([Lbl(j) for j in range(3)], ref, list(guide), list(chans), [m.copy() for m in masks])
assert isinstance(got, tuple), got
out, omasks, region, rep = got
rep.pop("_full")
print("per_body:", {k: v for k, v in rep.items() if k != "shifts"})

# Titan's haze ring, in the reference's place, away from Dione: each channel over its own haze level matches the
# reference's (it was the far moon's alignment there, 20 px off a filter)
d = np.hypot(xx - NEAR["x"], yy - NEAR["y"])
ring = (d > NEAR["r"] + 2) & (d < NEAR["r"] * (1 + RING) - 2) & (np.hypot(xx - FAR["x"], yy - FAR["y"]) > FAR["r"] + 60)
assert ring.sum() > 2000, int(ring.sum())
# ... and in colour, not drawn grey (the sky's copies of Titan in the far moon's alignment are, past the ring)
grey = 0.0 if region is None else float((np.asarray(region)[ring] > 0.05).mean())
assert grey < 0.05, grey
worst = max(float(np.abs(out[j][ring] / HAZE[j] - out[ref][ring] / HAZE[ref]).max()) for j in (0, 2))
assert worst < 0.1, worst
print(f"Titan's haze ring lines up in every channel (worst {worst:.3f} of its level)")
print("ok")
