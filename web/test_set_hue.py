"""One hue for a colour set whose bodies moved between its filters (obs_mosaic.set_hue, tint_hue, tinted_frame one_hue)
and its bench check (bench_checks/set_hue.py): synthetic. Run: python web/test_set_hue.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import numpy as np  # noqa: E402
import obs_mosaic as om  # noqa: E402
import color_image  # noqa: E402
from bench_checks import set_hue as sh  # noqa: E402

# true_colour_set: only a true colour set takes one hue; a false colour set's hue per pixel is its data
assert om.true_colour_set(["RED", "GRN", "BL1"]) and om.true_colour_set(["RED", "GRN", "VIO"])
assert not om.true_colour_set(["MT3", "CB2", "MT2"]) and not om.true_colour_set(["IR3", "GRN", "UV3"])
assert not om.true_colour_set(["RED", "BL1"])

# set_moves: the furthest any body of a set was moved, None planes and the "_away" key aside
assert om.set_moves({"_target": [[3.0, 4.0], None], "TETHYS": [[-24.8, 0.4], [9.4, -0.8], None]}) == np.hypot(24.8, 0.4)
assert om.set_moves(None) == 0.0 and om.set_moves({}) == 0.0

# tint_hue: a neutral set draws neutral; a warm one draws as warm on any gamma (its display ratios kept)
assert np.allclose(om.tint_hue([1, 1, 1], 2.2), 1.0, atol=1e-6)
for g in (2.2, 3.0):
    h = om.tint_hue([1.05, 1.0, 0.95], g)
    assert np.isclose(float(h @ np.asarray([0.2126, 0.7152, 0.0722])), 1.0)
    drawn = h ** (1 / g)
    assert np.isclose(drawn[0] / drawn[2], 1.05 / 0.95, rtol=1e-4)

# tinted_frame with one_hue: every lit pixel of the frame takes that one hue, however the set's channels stray (a
# set misregistered: red to the left of the body, blue to the right, green streaks)
H = W = 96
yy, xx = np.mgrid[:H, :W]
disk = (xx - 48) ** 2 + (yy - 48) ** 2 < 30 ** 2
grey = np.zeros((H, W, 4), np.uint8)
grey[..., 0] = np.where(disk, 150, 0)
grey[..., 3] = 255
colour = np.zeros((H, W, 4), np.uint8)
colour[..., 0] = np.where((xx - 44) ** 2 + (yy - 48) ** 2 < 30 ** 2, 190, 0)
colour[..., 1] = np.where(disk & (yy % 9 < 3), 200, np.where(disk, 140, 0))
colour[..., 2] = np.where((xx - 52) ** 2 + (yy - 48) ** 2 < 30 ** 2, 120, 0)
colour[..., 3] = 255
per_pixel = om.tinted_frame(colour, grey, 2.2)
one = om.tinted_frame(colour, grey, 2.2, one_hue=om.tint_hue([1.03, 1.0, 0.97], 2.2))
core = disk & ((xx - 48) ** 2 + (yy - 48) ** 2 < 24 ** 2)
r = one[..., 0][core].astype(float) / np.maximum(one[..., 2][core], 1)
assert r.std() < 0.02 and abs(r.mean() - 1.03 / 0.97) < 0.03, (r.mean(), r.std())
assert sh.spread(per_pixel) > sh.spread(one) and sh.spread(one) < 0.05, (sh.spread(per_pixel), sh.spread(one))
# a warm hue on a frame near white: no channel cut at white alone (rolled off with the others, calibration._shoulder)
bright = grey.copy()
bright[..., 0] = np.where(disk, 250, 0)
warm = om.tinted_frame(colour, bright, 2.2, one_hue=om.tint_hue([1.2, 1.0, 0.8], 2.2))
assert (warm[..., 0][disk] < 254).mean() > 0.99, (warm[..., 0][disk] >= 254).mean()
assert (warm[..., 0][core].astype(int) > warm[..., 2][core].astype(int)).all()   # (still warm)

# grey (speck path, the set's registration failed): no hue at all
g = om.tinted_frame(colour, grey, 2.2, speck=True)
assert (g[..., 0] == g[..., 2])[disk].all()

# set_hue: the colour as Full color draws the registered set; None when its registration leaves a channel unplaced
u = {"frames": [["nac_data/N1_1.png", "N1_1", "RED"], ["nac_data/N2_1.png", "N2_1", "GRN"], ["nac_data/N3_1.png", "N3_1", "BL1"]]}
chan = lambda v: np.where(disk, v, 0).astype(np.uint8)
real = color_image.load_aligned
try:
    color_image.load_aligned = lambda paths, **k: ([chan(160), chan(150), chan(140)], disk, None, {"aligned": ["ref", "matched", "matched"]})
    om._set_hues.clear()
    got = om.set_hue(u, ["N1_1", "N2_1", "N3_1"])
    assert np.allclose(got, np.array([160, 150, 140]) / 150, atol=1e-3), got
    color_image.load_aligned = lambda paths, **k: ([chan(160), chan(150), chan(140)], disk, None, {"aligned": ["ref", "not aligned", "matched"]})
    om._set_hues.clear()
    assert om.set_hue(u, ["N1_1", "N2_1", "N3_1"]) is None
    om._set_hues.clear()
    assert om.set_hue(u, ["N1_1", "N2_1"]) is None   # (not three channels)
    # set_hue_near: a set that does not register takes the nearest one's hue (no colour/grey flicker), grey only
    # when no set within SET_HUE_REACH cycles registers
    uu = {"frames": [[f"nac_data/N{j}_1.png", f"N{j}_1", "RED GRN BL1".split()[j % 3]] for j in range(12)]}
    color_image.load_aligned = lambda paths, **k: (([chan(160), chan(150), chan(140)], disk, None, {"aligned": ["ref", "not aligned", "m"]})
                                                   if "N3_1" in paths[0] else ([chan(170), chan(150), chan(130)], disk, None, {"aligned": ["ref", "m", "m"]}))
    om._set_hues.clear()
    near = om.set_hue_near(uu, [3, 4, 5])
    assert near is not None and np.allclose(near, np.array([170, 150, 130]) / 150, atol=1e-3), near
    color_image.load_aligned = lambda paths, **k: ([chan(160), chan(150), chan(140)], disk, None, {"aligned": ["ref", "not aligned", "m"]})
    om._set_hues.clear()
    assert om.set_hue_near(uu, [3, 4, 5]) is None
finally:
    color_image.load_aligned = real

# the bench check: only frames of moved sets are judged, and streaks fail it
class P:
    def __init__(self, pics, reps):
        self.pics, self.reports = pics, reps

    def frames(self):
        return sorted(self.pics)

    def load(self, f):
        return self.pics[f]
moved = {"tint": True, "per_body": {"TETHYS": [[-24.8, 0.4], [9.4, -0.8], None]}}
still = {"tint": True, "per_body": {"TETHYS": [[2.0, 0.0], None]}}
assert not sh.set_hue_streaks(P({"frame000.webp": per_pixel}, {"frame000.webp": moved})).ok
assert sh.set_hue_streaks(P({"frame000.webp": one}, {"frame000.webp": moved})).ok
r = sh.set_hue_streaks(P({"frame000.webp": per_pixel}, {"frame000.webp": still}))
assert r.ok and r.judged == 0
print("ok")
