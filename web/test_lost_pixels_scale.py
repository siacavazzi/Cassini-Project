"""obs_mosaic._lost_out: pass_scale's quarter size picture with the pixels a frame lost in downlink left out (set to
the median of the rest), so they no longer set the pass's black under its sky. Jupiter 2000's satellite search
(SATSRCHA000) lost 8 to 20% of every frame, calibrated to -5e-5 I/F under a sky of +2e-6: its black went there and
the empty sky drew mid gray. Synthetic frames. Run: python web/test_lost_pixels_scale.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import numpy as np  # noqa: E402
import obs_mosaic as om  # noqa: E402

rng = np.random.default_rng(3)
sky = 2e-6 + rng.normal(0, 7e-7, (1024, 1024)).astype(np.float32)
valid = np.ones((1024, 1024), bool)
valid[880:, :] = False                     # the last 144 lines lost in downlink
iof = sky.copy()
iof[~valid] = -5e-5                        # a zero DN calibrated: under the sky


class Label:
    def __init__(self, mask):
        self.mask = mask

    def valid_mask(self):
        if self.mask is None:
            raise KeyError("no LINES")
        return self.mask


# the lost pixels out: the 1st percentile is the sky's own again, no longer the lost pixels'
before = iof[::4, ::4]
after = om._lost_out(iof, Label(valid))
assert np.percentile(before, 1) < -4e-5, np.percentile(before, 1)
assert abs(np.percentile(after, 1) - np.percentile(sky[::4, ::4][valid[::4, ::4]], 1)) < 2e-7, np.percentile(after, 1)
assert after.dtype == np.float32 and after.shape == (256, 256)
# the merge's own mask is used before the label's
assert np.array_equal(om._lost_out(iof, Label(None), valid), after)
# a frame that lost nothing, or whose label has no mask: exactly as before
assert np.array_equal(om._lost_out(sky, Label(np.ones((1024, 1024), bool))), sky[::4, ::4])
assert np.array_equal(om._lost_out(iof, Label(None)), before)
# a mask of another size (a summed frame's at the camera's size) is not used
assert np.array_equal(om._lost_out(iof, Label(valid[::2, ::2])), before)
# a lost pixel above the rest's median (a garbled line) is left as it was: the black can only go up
bright = iof.copy()
bright[880:900, :] = 5e-5
got = om._lost_out(bright, Label(valid))
assert np.array_equal(got[220:225], bright[::4, ::4][220:225]) and float(got[230, 0]) == float(np.median(bright[::4, ::4][valid[::4, ::4]]))
# a frame that lost less than LOST_SHARE (a summed frame's first and last columns): exactly as before
few = np.ones((1024, 1024), bool)
few[:, :4] = False                         # 0.4% of the frame
assert np.array_equal(om._lost_out(iof, Label(few)), before)
# and the dark sky pass_scale measures the black on is the sky, not the lost band
assert float(np.median(after[om._dark_sky(after)])) > 0
print("ok")
