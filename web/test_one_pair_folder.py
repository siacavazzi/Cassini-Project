"""A one-pair mosaic's folder (obs_mosaic.ONE_PAIR) is named before its plan is worked out: folder() works out the
pass's filters itself (_one_paired), so the plan and the pictures made after it share one folder."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import obs_mosaic as om  # noqa: E402

real = om._filters
calls = []


def fake(u):
    calls.append(u["key"])
    u["one_pair"] = True


om._filters = fake
try:
    u = {"key": ("TITAN", "ISS_181TI_X001_CIRS", "N", 1), "mosaic": True, "kind": "mosaic",
         "frames": [("p", "N0_1", "CB3", 0.0, 938.0, 0, 0, 1e6)]}
    assert om.folder(u, "/c").endswith(om.ONE_PAIR) and calls, om.folder(u, "/c")
    calls.clear()
    om.folder(u, "/c")
    assert not calls   # worked out once, kept on u
    # a movie or a pass named by key alone is left as it was
    assert not om._one_paired({"key": ("TITAN", "X", "N", 0), "kind": "movie", "frames": [()]}) and not calls
    assert not om._one_paired({"key": ("TITAN", "X", "N", 0), "mosaic": True}) and not calls
finally:
    om._filters = real
print("one-pair folder: ok")
