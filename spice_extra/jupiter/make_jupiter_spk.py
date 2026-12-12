"""
Makes Jupiter_2001_spk.bsp: Jupiter (599) and the Galilean moons (501-504) relative to the Jupiter barycentre (5) for
the part of the cruise the mission kernels leave without them (bootleg_autonav.JUPITER_SPK).

Why: the 2001 meta-kernel (cas_2001_iss_v25.tm) has Jupiter's own body and its moons only in
co_1999312_01066_o_cru_v1.bsp, which ends 2001-066T11:58:56 (2001-03-07 12:00 UTC); the next cruise SPK,
041014R_SCPSE_01066_04199.bsp, has the barycentre (5) but not 599. Every Jupiter frame after that failed find_target
with SPICE(SPKINSUFFDATA) and was published as taken, uncentred (Sam 2026-12-12: 1,335 frames, 2001-03-07 to
2001-04-29), and sky frames in the same months could not be checked for Jupiter.

Source: NAIF's Jupiter satellite ephemeris jup365.bsp
(https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/jup365.bsp, 1.1 GB). Its states are written as
type 13 (Hermite) segments sampled every STEP seconds over [START, END] only, so nothing before the gap changes (the
mission kernels keep every frame they placed). Sampling error is checked against jup365 halfway between samples
and printed (well under a metre).

    python spice_extra/jupiter/make_jupiter_spk.py /path/to/jup365.bsp
"""
import os
import sys

import numpy as np
import spiceypy as sp

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Jupiter_2001_spk.bsp")
START = "2001-03-07T11:58:00"   # a minute before co_1999312_01066_o_cru_v1.bsp ends: no gap at the seam
END = "2002-01-01T00:00:00"     # past the last Jupiter frame of the cruise (2001)
STEP = 1800.0                   # s (Io turns 1/84 of its orbit in that time)
DEGREE = 7
BODIES = (599, 501, 502, 503, 504)
CENTRE = 5


def main(source):
    here = os.path.dirname(os.path.abspath(source))
    lsk = os.environ.get("CASSINI_LSK") or os.path.join(here, "naif0012.tls")
    sp.furnsh(lsk)
    sp.furnsh(source)
    et0, et1 = sp.str2et(START), sp.str2et(END)
    ets = np.arange(et0, et1 + STEP, STEP)
    if os.path.exists(OUT):
        os.remove(OUT)
    h = sp.spkopn(OUT, "Jupiter 2001 from jup365", 4096)
    for body in BODIES:
        states = np.array([sp.spkgeo(body, float(t), "J2000", CENTRE)[0] for t in ets])
        sp.spkw13(h, body, CENTRE, "J2000", float(ets[0]), float(ets[-1]), f"{body} from jup365.bsp",
                  DEGREE, len(ets), states.tolist(), ets.tolist())
        print(body, len(ets), "states")
    sp.spkcls(h)
    # how far the written kernel is from jup365 halfway between its samples
    mids = ets[:-1] + STEP / 2
    pick = mids[:: max(1, len(mids) // 500)]
    want = {b: np.array([sp.spkgeo(b, float(t), "J2000", CENTRE)[0][:3] for t in pick]) for b in BODIES}
    sp.kclear()
    sp.furnsh(lsk)
    sp.furnsh(OUT)
    for b in BODIES:
        got = np.array([sp.spkgeo(b, float(t), "J2000", CENTRE)[0][:3] for t in pick])
        print(b, "largest difference from jup365: %.3f m" % (1000 * np.abs(got - want[b]).max()))
    print(OUT, os.path.getsize(OUT), "bytes")


def write_frames():
    """frames.lis: every index frame whose middle is inside [START, END] (Image_index.csv's IMAGE_MID_TIME, day of year
    form), the frames the kernel can change."""
    import csv
    root = os.path.dirname(os.path.dirname(HERE))
    # (index times are 2001-067T15:41:05.782Z: compared as day-of-year text, START in that form)
    t0, t1 = "2001-066T11:58", "2002-001T00:00"
    out = sorted(r["path"].rsplit("/", 1)[-1].split(".")[0] for r in csv.DictReader(open(os.path.join(root, "Image_index.csv")))
                 if r["path"] and t0 <= (r["IMAGE_MID_TIME"] or "")[:14] < t1)
    with open(os.path.join(HERE, "frames.lis"), "w") as f:
        f.write("\n".join(out) + "\n")
    print(len(out), "frames")


if __name__ == "__main__":
    if sys.argv[1] == "--frames":
        write_frames()
    else:
        main(sys.argv[1])
