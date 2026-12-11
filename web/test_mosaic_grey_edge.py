"""A colour mosaic's edge over its gray base (obs_mosaic.over_grey, match_grey; PR 676, Sam 12-04): the 2011-01-12
storm map movie (143SA REGMAP003, WAC, an MT3 base under MT3/CB2/MT2) faded to near black along its outer edge, with
light fingers, because
- the base went a pixel or two past the colour along the edge (a lap's base tile a little further out as the pointing
  drifts) and the colour faded into that sliver over the whole feather, and
- the methane base is 20-50x dimmer than the colour and its match was held at LUM_MATCH's 4.
Checked here:
- a 2 px base sliver past the colour leaves the colour's edge as it is (no fade into the sliver), and the sliver is
  drawn in the base
- a base reaching well past the colour still fades the colour into it over the feather
- a base 30x dimmer than the colour, measured where both overlap, is matched past 4x (LUM_MATCH_BOTH); measured only
  across an edge (no overlap) it keeps LUM_MATCH's cap
Run: python web/test_mosaic_grey_edge.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
import numpy as np  # noqa: E402
import calibration  # noqa: E402
import obs_mosaic as om  # noqa: E402

GAMMA = 2.2
H, W = 200, 400
COLOUR = (180, 150, 110)


def colour_over(x1):
    """A flat colour picture covering columns 0..x1 (opaque)."""
    c = np.zeros((H, W, 4), np.uint8)
    c[:, :x1] = (*COLOUR, 255)
    return c


def base_to(x1, level):
    """A flat gray base covering columns 0..x1 at this level."""
    g = np.zeros((H, W, 4), np.uint8)
    g[:, :x1] = (level, level, level, 255)
    return g


def dimmer(times):
    """The level of a base `times` dimmer (linear) than the colour's green."""
    lin = calibration.decode(np.float32(COLOUR[1]) / 255, GAMMA) / times
    return int(round(float(calibration.encode(np.float32(lin), GAMMA)) * 255))


k = 0.5   # feather = LUM_FEATHER px
feather = max(8, round(om.LUM_FEATHER * k / 0.5))
edge = 300
dim = dimmer(30)
assert dim < 40, dim

# 1. a 2 px sliver of a dim base past the colour: the colour is whole right up to its edge
out = om.over_grey(colour_over(edge), base_to(edge + 2, dim), k, GAMMA)
row = out[H // 2]
assert np.abs(row[edge - feather:edge, :3].astype(int) - COLOUR).max() <= 1, row[edge - feather:edge:8, :3]
assert row[edge, 3] == 255 and row[edge + 2, 3] == 0
print(f"2 px sliver: colour whole to its edge ({tuple(row[edge - 1, :3])}), sliver drawn ({tuple(row[edge, :3])})")

# (the sliver is the base matched to the colour over their overlap, so it is the colour's own brightness)
assert np.abs(row[edge, :3].astype(int) - COLOUR).max() <= 3, row[edge, :3]

# 2. a base reaching well past the colour (a gray-only pointing beside a colour one) still takes over over the feather
out = om.over_grey(colour_over(edge), base_to(W, 120), k, GAMMA)[H // 2]
assert np.abs(out[edge - feather - 2, :3].astype(int) - COLOUR).max() <= 1
assert np.abs(out[edge - 2, :3].astype(int) - out[edge + 20, :3].astype(int)).max() <= 3, (out[edge - 2], out[edge + 20])
print("wide base: colour fades into it over the feather")

# 3. the match of a base 30x dimmer: past 4x where both overlap, capped at 4x across an edge alone
c = colour_over(edge)
g = base_to(W, dim)
ca = c[..., 3].astype(np.float32) / 255
only = (g[..., 3] > 127) & (c[..., 3] < 127)
gain = om.match_grey(c, g, ca, only, feather, GAMMA)
assert gain is not None and gain[1] > 20, gain
g_out = base_to(W, dim)
g_out[:, :edge, 3] = 0
gain_edge = om.match_grey(c, g_out, ca, (g_out[..., 3] > 127) & (c[..., 3] < 127), feather, GAMMA)
assert gain_edge is not None and np.allclose(gain_edge, om.LUM_MATCH[1]), gain_edge
print(f"dim base matched on the overlap: {np.round(gain, 1)} (edge only: {gain_edge})")
print("ok")
