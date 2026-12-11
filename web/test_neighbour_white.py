"""
calibration._balanced_scale's not_white (color_image.neighbour_disks): a small bright moon beside the body the frame
shows does not set the white. Titan with Tethys at the frame's edge (139TI SFAD002, N1666108461_1) was drawn a third
darker than the sets either side, an olive Titan in its movie.
A synthetic channel: a big disk at I/F 0.2 and a small one at 1.0 beside it. With the small disk left out, the white is
the big disk's; without it, the small one's.
Run: python web/test_neighbour_white.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np  # noqa: E402
import calibration as cal  # noqa: E402

N = 512
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
big = np.hypot(xx - 220, yy - 260) < 150
small = np.hypot(xx - 440, yy - 420) < 40
iof = np.where(big, 0.2, 0.0) + np.where(small, 1.0, 0.0) + np.random.default_rng(1).normal(0, 0.002, (N, N))
iofs = [iof.astype(np.float32)] * 3
_, _, white_before, _ = cal._balanced_scale(iofs)
_, _, white_after, _ = cal._balanced_scale(iofs, not_white=np.hypot(xx - 440, yy - 420) < 44)
print(f"white with the moon {white_before:.3f}, without {white_after:.3f}")
assert white_before > 0.7, white_before
assert 0.15 < white_after < 0.25, white_after
# a mask over everything lit leaves the white as before (nothing left to measure on)
_, _, white_all, _ = cal._balanced_scale(iofs, not_white=np.ones((N, N), bool))
assert abs(white_all - white_before) < 1e-6, white_all
print("ok")
