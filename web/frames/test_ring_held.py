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




def _fake_spice(monkeypatch_fail):
    """_ring_view's SPICE calls on a fake geometry row: spkpos fails the first monkeypatch_fail times."""
    import bootleg_autonav as ba
    import spiceypy as sp
    calls = {"n": 0}

    class Db:
        def execute(self, *a):
            return self

        def fetchone(self):
            return (1.0e8, "CASSINI_ISS_NAC")

    def spkpos(*a):
        calls["n"] += 1
        if calls["n"] <= monkeypatch_fail:
            raise RuntimeError("SpiceNOLOADEDFILES: no kernels loaded (another thread cleared the pool)")
        return [np.array([0.0, 0.0, 1.0e5]), 0.0]

    saved = (ba.geometry_off, ba._geometry_db, ba.pixel_scale, sp.spkpos, sp.pxform, om._with_kernels)
    ba.geometry_off, ba._geometry_db, ba.pixel_scale = (lambda: False), (lambda: Db()), (lambda cam: SCALE)
    sp.spkpos, sp.pxform, om._with_kernels = spkpos, (lambda *a: np.eye(3)), (lambda t: True)
    return calls, saved


def _unfake(saved):
    import bootleg_autonav as ba
    import spiceypy as sp
    ba.geometry_off, ba._geometry_db, ba.pixel_scale, sp.spkpos, sp.pxform, om._with_kernels = saved


def test_ring_view_tries_again_on_fresh_kernels():
    # (12-12: a pool another thread left cleared answered nothing once; the year loaded afresh answers)
    calls, saved = _fake_spice(1)
    try:
        v = om._ring_view("N1493734287_1", 1115041460.0)
    finally:
        _unfake(saved)
    assert v is not None and calls["n"] == 2


def test_ring_view_without_an_answer_is_a_recorded_failure():
    import failures
    calls, saved = _fake_spice(99)
    before = len(failures._recent)
    try:
        v = om._ring_view("N1493734287_1", 1115041460.0)
    finally:
        _unfake(saved)
    assert v is None and calls["n"] == 2
    assert len(failures._recent) == before + 1, "the held-view rule's lost answer is a pipeline failure, not quiet"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
