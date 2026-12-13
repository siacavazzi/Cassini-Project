"""Check the Jupiter 2001 SPK (spice_extra/jupiter): it is loaded with the extra kernels, places Jupiter and the Galilean
moons relative to the barycentre from the moment the mission's cruise SPK ends (2001-066T11:58:56) to the end of 2001
and not before, and the frames of its span are tagged so the geometry cache works them out again once.
Run: python web/test_jupiter_spk.py"""
import os
import sys
import tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["CASSINI_GEOMETRY_CACHE"] = os.path.join(tempfile.mkdtemp(), "geometry.sqlite")
os.environ.pop("CASSINI_JUPITER_SPK", None)
sys.path.insert(0, ROOT)
import spiceypy as sp  # noqa: E402
import bootleg_autonav as ba  # noqa: E402

spk = os.path.join(ba.JUPITER_DIR, ba.JUPITER_SPK)
assert spk in ba.extra_kernels(), ba.extra_kernels()
ids = sp.spkobj(spk, sp.cell_int(100))
assert sorted(ids) == [501, 502, 503, 504, 599], list(ids)
cov = sp.spkcov(spk, 599, sp.cell_double(10))
start, end = sp.wnfetd(cov, 0)
# 2001-03-07T11:58 to 2002-01-01: 2001-03-07 12:00 TDB is 37,281,600 + 65 days... about 37.3 Ms past J2000
assert 3.72e7 < start < 3.73e7 and end > 6.31e7, (start, end)
frames = ba.jupiter_frames()
assert "N1362758004_1" in frames and "N1362619927_1" not in frames and len(frames) > 4000, len(frames)
tag = ba.pointing_tag("N1362758004_1")
assert tag and tag.split("+")[-1] == ba.pointing_tags()[2] and tag.endswith(ba.pointing_tags()[2]), tag
assert ba.pointing_tag("N1362619927_1") is None or ba.JUPITER_TAG not in ba.pointing_tag("N1362619927_1")
os.environ["CASSINI_JUPITER_SPK"] = "0"
ba._jupiter_frames = None
assert spk not in ba.extra_kernels() and ba.jupiter_frames() == set()
print("ok")
