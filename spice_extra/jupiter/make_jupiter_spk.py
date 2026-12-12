"""
Makes Jupiter_2001_spk.bsp: Jupiter (599) and the Galilean moons (501-504) relative to the Jupiter barycentre (5) for
the times the mission kernels leave without them (WINDOWS; bootleg_autonav.JUPITER_SPK).

Why: the 2001 meta-kernel (cas_2001_iss_v25.tm) has Jupiter's own body and its moons only in
co_1999312_01066_o_cru_v1.bsp, which ends 2001-066T11:58:56 (2001-03-07 12:00 UTC); the next cruise SPK,
041014R_SCPSE_01066_04199.bsp, has the barycentre (5) but not 599. Every Jupiter frame after that failed find_target
with SPICE(SPKINSUFFDATA) and was published as taken, uncentred (Sam 2026-12-12: 1,335 frames, 2001-03-07 to
2001-04-29), and sky frames in the same months could not be checked for Jupiter.

Source: NAIF's Jupiter satellite ephemeris jup365.bsp
(https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/jup365.bsp, 1.1 GB). Its states are written as
type 13 (Hermite) segments sampled every STEP seconds over WINDOWS only, so nothing the mission kernels cover changes
(they keep every frame they placed). Sampling error is checked against jup365 halfway between samples
and printed (well under a metre).

    python spice_extra/jupiter/make_jupiter_spk.py /path/to/jup365.bsp
"""
import os
import sys

import numpy as np
import spiceypy as sp

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Jupiter_2001_spk.bsp")
# where the mission kernels have no Jupiter but the index has frames that need it (web/frames/kernel_coverage.py):
# the cruise after co_1999312_01066_o_cru_v1.bsp ends (a minute before, so no gap at the seam), and the two Jupiter
# calibration frames of 2004-135 (IOSIC_C44JU_JUPITRCAL007_SI). Each: the kernel's span (from 3 h before the first
# frame there: Jupiter is placed where it was when the light left it, 45 min earlier from Saturn), then the index's
WINDOWS = [("2001-03-07T11:58:00", "2002-01-01T00:00:00", "2001-066T11:58", "2002-001T00:00"),
           ("2004-05-14T02:00:00", "2004-05-14T08:00:00", "2004-135T05:00", "2004-135T07:20")]
STEP = 1800.0                   # s (Io turns 1/84 of its orbit in that time)
DEGREE = 7
BODIES = (599, 501, 502, 503, 504)
CENTRE = 5


def main(source):
    here = os.path.dirname(os.path.abspath(source))
    lsk = os.environ.get("CASSINI_LSK") or os.path.join(here, "naif0012.tls")
    sp.furnsh(lsk)
    sp.furnsh(source)
    if os.path.exists(OUT):
        os.remove(OUT)
    h = sp.spkopn(OUT, "Jupiter from jup365", 4096)
    picks = []
    for start, end, _, _ in WINDOWS:
        et0, et1 = sp.str2et(start), sp.str2et(end)
        ets = np.arange(et0, et1 + STEP, STEP)
        for body in BODIES:
            states = np.array([sp.spkgeo(body, float(t), "J2000", CENTRE)[0] for t in ets])
            sp.spkw13(h, body, CENTRE, "J2000", float(ets[0]), float(ets[-1]), f"{body} from jup365.bsp",
                      DEGREE, len(ets), states.tolist(), ets.tolist())
        print(start, end, len(ets), "states a body")
        mids = ets[:-1] + STEP / 2
        picks += list(mids[:: max(1, len(mids) // 300)])
    sp.spkcls(h)
    # how far the written kernel is from jup365 halfway between its samples
    want = {b: np.array([sp.spkgeo(b, float(t), "J2000", CENTRE)[0][:3] for t in picks]) for b in BODIES}
    sp.kclear()
    sp.furnsh(lsk)
    sp.furnsh(OUT)
    for b in BODIES:
        got = np.array([sp.spkgeo(b, float(t), "J2000", CENTRE)[0][:3] for t in picks])
        print(b, "largest difference from jup365: %.3f m" % (1000 * np.abs(got - want[b]).max()))
    print(OUT, os.path.getsize(OUT), "bytes")


def write_frames():
    """frames.lis: every index frame whose middle is inside one of WINDOWS (Image_index.csv's IMAGE_MID_TIME, day of
    year form), the frames the kernel can change."""
    import csv
    root = os.path.dirname(os.path.dirname(HERE))
    # (index times are 2001-067T15:41:05.782Z: compared as day-of-year text, WINDOWS' own in that form)
    out = sorted(r["path"].rsplit("/", 1)[-1].split(".")[0] for r in csv.DictReader(open(os.path.join(root, "Image_index.csv")))
                 if r["path"] and any(t0 <= (r["IMAGE_MID_TIME"] or "")[:14] < t1 for _, _, t0, t1 in WINDOWS))
    with open(os.path.join(HERE, "frames.lis"), "w") as f:
        f.write("\n".join(out) + "\n")
    print(len(out), "frames")


if __name__ == "__main__":
    if sys.argv[1] == "--frames":
        write_frames()
    else:
        main(sys.argv[1])
