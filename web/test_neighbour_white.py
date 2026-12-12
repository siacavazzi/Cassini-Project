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

# (positions on the full 1024 px grid, from its top left, as _frame_bodies gives them)
# which bodies are neighbours (color_image.neighbour_disks): the ones covering less of the frame than the body covering
# most of it, not the ones smaller than the label's target. 120EN FP3SPMAP001, W1635842872_1: target Saturn 5,085 px off
# the frame, Enceladus filling it; Enceladus was taken for a neighbour, left out of its own white, drawn flat white.
import color_image as ci  # noqa: E402


class Lbl:
    def __init__(self, target, bodies):
        self.info = {"TARGET_NAME": f'"{target}"'}
        self.bodies = bodies


ci._frame_bodies = lambda lbl: lbl.bodies
far = Lbl("SATURN", [("SATURN", 5597.0, 392.0, 4000.0, 0), ("ENCELADUS", 512.0, 512.0, 900.0, 0)])
assert ci.neighbour_disks([far], (N, N)) is None, "the moon filling the frame was left out of its own white"
# Titan filling most of the frame with Tethys at its edge: Tethys is still left out
pair = Lbl("TITAN", [("TITAN", 412.0, 512.0, 400.0, 0), ("TETHYS", 932.0, 932.0, 40.0, 0)])
d = ci.neighbour_disks([pair], (1024, 1024))
assert d is not None and d[932, 932] and not d[512, 412], "Tethys not left out, or Titan left out"
# Saturn behind a small moon the label targets: Saturn is bigger, the scene, never left out; a smaller moon is
behind = Lbl("MIMAS", [("MIMAS", 512.0, 512.0, 60.0, 0), ("SATURN", 1500.0, 512.0, 2000.0, 0), ("PAN", 200.0, 200.0, 12.0, 0)])
d = ci.neighbour_disks([behind], (1024, 1024))
assert d is not None and d[200, 200] and not d[512, 512] and not d[512, 1000], "Saturn or Mimas left out, or Pan kept"
# the label's target on the frame but the frame filled by a smaller body (Saturn's limb in a corner, Titan filling it):
# the body filling it is never left out
corner = Lbl("SATURN", [("SATURN", -3000.0, -3000.0, 4000.0, 0), ("TITAN", 600.0, 600.0, 500.0, 0)])
assert ci.neighbour_disks([corner], (1024, 1024)) is None, "the body filling the frame was left out"
# a body listed twice (its target place, and the bodies table's a little off) is not its own neighbour
twice = Lbl("SATURN", [("SATURN", 512.0, 900.0, 1200.0, 0), ("SATURN", 520.0, 905.0, 1180.0, 0)])
assert ci.neighbour_disks([twice], (1024, 1024)) is None, "Saturn left out of its own white"
print("ok")
