"""obs_mosaic._ring_held: a ring pass whose rings stay where its first frame shows them while its places on Saturn's
centre spread is one view (a movie), and a scan whose rings move with its places stays a mosaic (227RI_PROPRETRG001
2015-12-06: one view laid out 14 times in a staircase; 098RI_TMAPN30LP001 W_3: a seamless scan, ratio 1)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import obs_mosaic as om  # noqa: E402

G = om.RING_HELD_GRID
CENTRE = 511.5
SCALE = 1 / 6.0e-6   # px per radian, the NAC's


def view(shift_px):
    """A frame looking straight down -z from 100,000 km at a plane of ring points, its pixels shifted by shift_px."""
    g = np.linspace(0, 1023, G)
    s, l = np.meshgrid(g, g)
    pos = np.array([0.0, 0.0, 1.0e5])
    cam = np.diag([1.0, 1.0, -1.0])   # camera z down to the plane
    # the plane point each pixel sees, for a camera whose view has moved by shift_px along x
    x = (CENTRE - (s + shift_px)) / SCALE * 1.0e5
    y = (CENTRE - l) / SCALE * 1.0e5
    point = np.stack([x, y, np.zeros_like(x)], -1)
    return {"pos": pos, "cam": cam, "scale": SCALE, "centre": CENTRE, "point": point, "s": s, "l": l,
            "on": np.ones_like(s, bool), "disk": False}


def pass_of(canvas_step):
    frames = [("p", f"N{k}", "CL1/CL2", 1000.0 + 37 * k, 0, -canvas_step * k * om.FRAME, 0.0, 1.0) for k in range(8)]
    return {"key": ("SATURN", "ISS_227RI_PROPRETRG001_PRIME", "N", 1), "frames": frames, "z": 1.0}


def judged(canvas_step, ring_step):
    real = om._ring_view
    om._ring_helds.clear()
    try:
        om._ring_view = lambda fid, t: view(ring_step * int(fid[1:]) * om.FRAME)
        return om._ring_held(pass_of(canvas_step))
    finally:
        om._ring_view = real


def test_rings_held_while_canvas_slides_is_one_view():
    assert judged(0.3, 0.003)


def test_scan_whose_rings_move_with_places_stays_a_mosaic():
    assert not judged(0.05, 0.05)
    assert not judged(0.3, 0.3)


def test_rings_leaving_the_first_view_stay_a_mosaic():
    assert not judged(2.0, 0.1)   # rings 0.7 of a frame from the first view by the last frame


def test_not_a_ring_pass():
    u = pass_of(0.3)
    u["key"] = ("SATURN", "ISS_227SA_STORM001_PRIME", "N", 1)
    assert not om._ring_held(u)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
