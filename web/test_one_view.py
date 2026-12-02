"""A pass and its Auto center view are the same whatever steps the request that asks first has off (reel.geometry).

stacking.places answers for the request: with "calibrate" or "geom" off a WAC frame is drawn uncorrected, and its
place is SPICE's own, 0.09% smaller than on the corrected frame (bootleg_autonav.linear_ratio). obs_mosaic.units
keeps an observation's passes, and centre_view a pass's view, for every request after the first. Read as the
request has it, the first request decided the places for all the others (2026-12-02): on a second publish run the
Raw stills (off=all) are looked up first, SATURN ISS_195SA_NPOLMOV001_VIMS's 128 WAC frames got SPICE's own places,
their pointings came just inside hold_of's 256 px where as drawn they are just outside it, and every still of the
pass was looked for in the held stills' folder (ctr13h1), where there is none; the publisher read them as missing and
looked every URL up again.

Here: a WAC stare on Saturn's disk in a geometry cache of its own, its pointings 255.9 px from their middle as SPICE
has them and 256.1 px as drawn. Asked Raw first or processed first, its passes, views and folders are the same, and
they are the processed picture's (not held), as the pre-build decides a Raw still's view (prebuild.centred). With
reel.geometry as it was (stacking.places as the request has it) the same questions give a held view when Raw asks
first: the case does sit on the edge.
Run: python web/test_one_view.py"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import pandas as pd  # noqa: E402
import obs_mosaic as om  # noqa: E402  (puts the repository's own modules on the path)
import frame_server as fs  # noqa: E402
import bootleg_autonav as ba  # noqa: E402
import calibration  # noqa: E402
import geometric_correction as gc  # noqa: E402
import stacking  # noqa: E402

reel = om.reel
OBS, Z = "ISS_195SA_TESTSTARE001_VIMS", 9.3e5
SCALE = gc.LINEAR_SCALE * 200.77 / gc.F_LINEAR     # SPICE's own pixels a radian (the kernel's 200.77 mm)
RATIO = gc.LINEAR_SCALE / SCALE                    # 1.00093: the corrected frame's pixels over SPICE's
EDGE = om.HOLD_SPREAD * om.FRAME                   # 256 px: hold_of's limit
SPREAD = 255.9                                     # px from the middle pointing, as SPICE has it
assert SPREAD < EDGE < SPREAD * RATIO
# five pointings across Saturn's disk (1085 px in radius here: too big for the view, so the stills are north up
# where they are, and held when the pointings keep within EDGE)
PLACES = [(790.0 + k * SPREAD / 2, 220.0) for k in (-2, -1, 0, 1, 2)]
IDS = [f"W{1753228139 + 60 * n}_1" for n in range(len(PLACES))]
KEPT = (om._units, om._unit_of, om._centre_of, om._centre_views, om._view_turns, om._view_axes, om._seen, om._boxes)


def cache(folder):
    """A geometry cache holding the stare's frames as SPICE places them, and the index's rows for them."""
    ba.GEOMETRY_CACHE = os.path.join(folder, "geometry.sqlite")
    db = sqlite3.connect(ba.GEOMETRY_CACHE)
    db.execute("CREATE TABLE target (frame TEXT PRIMARY KEY, version INTEGER, x REAL, y REAL, z REAL, angle REAL, "
               "et REAL, camera TEXT, target TEXT, scale REAL, error TEXT)")
    db.executemany("INSERT INTO target VALUES (?, ?, ?, ?, ?, 0.0, ?, ?, 'SATURN', ?, NULL)",
                   [(i, ba.GEOMETRY_VERSION, x, y, Z, 4.3e8 + 60 * n, ba.CAMERA_FRAMES["WAC"], SCALE)
                    for n, (i, (x, y)) in enumerate(zip(IDS, PLACES))])
    db.commit()
    db.close()
    idx = pd.DataFrame([{"path": f"x/{i}.png", "id": i, "filter1": "CL1", "filter2": "CL2",
                         "seconds_1970": 1374500000.0 + 60 * n, "TARGET_NAME": "SATURN", "OBSERVATION_ID": OBS,
                         "INSTRUMENT_ID": "ISSWA"} for n, i in enumerate(IDS)])
    groups = idx.groupby(["TARGET_NAME", "OBSERVATION_ID", "INSTRUMENT_ID"], sort=False).indices
    rows = dict(zip(idx["id"], range(len(idx))))
    om._observations = lambda: (idx, groups)
    om._row_of = lambda: (idx, rows)
    reel.wavelength = lambda inst, f: 600


def asked(raw_first):
    """What a process answers that is asked for frame IDS[1]'s Raw still and then IDS[3]'s processed one (raw_first),
    or the other way round: (the Raw request's view, the processed request's view, the pass's frames)."""
    for kept in KEPT:
        kept.clear()

    def raw():
        with calibration.stepping(calibration.ALL):
            return om.centre_view(IDS[1]), om.centre_view(IDS[3])

    def processed():
        return om.centre_view(IDS[1]), om.centre_view(IDS[3])
    got = (raw(), processed()) if raw_first else (processed(), raw())[::-1]
    return got[0], got[1], om.units("SATURN", OBS, "W")[0]["frames"]


def folders(views):
    return [fs.centre_folder("proc", v) for v in views]


def test_places():
    """the premise: the request's steps change a WAC frame's place (stacking.places), and never reel.geometry's"""
    plain = stacking.places(IDS)
    with calibration.stepping(calibration.ALL):
        raw, kept = stacking.places(IDS), reel.geometry(IDS)
    with calibration.stepping("geom"):
        assert stacking.places(IDS) == raw and reel.geometry(IDS) == plain
    for i, (x, y) in zip(IDS, PLACES):
        assert raw[i] == (x, y, Z)
        assert abs(plain[i][0] - x * RATIO) < 1e-9 and abs(plain[i][1] - y * RATIO) < 1e-9 and plain[i][2] == Z
    assert kept == plain == reel.geometry(IDS)
    assert abs(RATIO - 1.000926) < 1e-6


def test_one_view():
    """Raw first or processed first: the same pass, the same views, the same folders, and they are the processed
    picture's"""
    a_raw, a_plain, a_frames = asked(raw_first=True)
    b_raw, b_plain, b_frames = asked(raw_first=False)
    assert a_frames == b_frames and len(a_frames) == len(IDS)
    assert [fr[5] for fr in a_frames] == [x * RATIO for x, _ in PLACES]      # as drawn with every step on
    assert a_raw == a_plain == b_raw == b_plain
    for view in a_plain:
        assert view["north"] and not view["centre"] and "hold" not in view and view["side"] == om.FRAME, view
    assert folders(a_raw) == folders(a_plain) == folders(b_plain) == [f"proc-{fs.CENTRE_VERSION}-s{om.FRAME}"] * 2


def test_the_case_is_on_the_edge():
    """with reel.geometry as it was, the first request decides: Raw first, the pass's stills are held (another
    folder); processed first, they are not. So test_one_view fails on the code before."""
    now, reel.geometry = reel.geometry, stacking.places
    try:
        a_raw, a_plain, a_frames = asked(raw_first=True)
        b_raw, b_plain, b_frames = asked(raw_first=False)
    finally:
        reel.geometry = now
    assert [fr[5] for fr in a_frames] == [x for x, _ in PLACES] != [fr[5] for fr in b_frames]
    assert all("hold" in v for v in a_plain) and not any("hold" in v for v in b_plain)
    held = f"proc-{fs.CENTRE_VERSION}{om.HOLD_RULE}-s{om.FRAME}"
    assert folders(a_plain) == [held] * 2 != folders(b_plain)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        cache(folder)
        test_places()
        test_one_view()
        test_the_case_is_on_the_edge()
        test_one_view()   # (and again after the old way was used: nothing of it is left behind)
    print("ok")
