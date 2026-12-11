"""The movie look's folder tag (obs_mosaic.look_tag): only a movie pass the look draws differently from main gets its
own movie folder; a pass whose view stays main's and that S2 does not sharpen keeps main's folder and pictures, so a
rebuild redraws only the passes that change (PR 660 review, 12-04)."""
import os
import sys

os.environ.pop("MOVIE_LOOK_VIEW", None)
os.environ.pop("MOVIE_LOOK_SHARP", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import numpy as np  # noqa: E402
import obs_mosaic as om  # noqa: E402

assert om.LOOK_TAG, "the look is on by default on this branch"
F = om.FRAME


def unit(name, boxes):
    return {"movie": True, "mosaic": False, "key": ("SATURN", name, "N", 0), "z": 1e6,
            "frames": [[f"p{j}", f"N{j}_1", "CL1/CL2", float(j), 0, 0.0, 0.0, 1e6] for j in range(len(boxes))],
            "_boxes": np.array(boxes, float)}


om.folder = lambda u, cache: os.path.join(cache, u["key"][1])
om.plan = lambda u, cache: {"display_scale": {"filled": False}}
om.pass_seen = lambda u: None                     # (not centred on a body)
om.pass_boxes = lambda u: u["_boxes"]
om._inside_body = lambda u: False
om.movie_footprint = lambda u, cache, p=None: tuple(np.r_[u["_boxes"][:, :2].min(0), u["_boxes"][:, 2:].max(0)] + [-60, -60, 60, 60])

# a stare: every frame on the same place, main's view the footprint with its margin round them -> the look cuts it to
# the frames' own box: its own folder
stare = unit("STARE", [(-F / 2, -F / 2, F / 2, F / 2)] * 6)
assert om.look_changes(stare, "/c") and om.look_tag(stare, "/c") == om.LOOK_TAG

# a ring scan drifting a third of a frame a frame (the rings, a plume pass): main's view, main's folder and pictures
scan = unit("SCAN", [(-F / 2 + 30 * j, -F / 2, F / 2 + 30 * j, F / 2) for j in range(12)])
assert not om.look_changes(scan, "/c") and om.look_tag(scan, "/c") == ""

# a mosaic, a feature track, no cache: never tagged
assert om.look_tag(dict(stare, mosaic=True), "/c") == "" and om.look_tag(dict(stare, track=True), "/c") == ""
assert om.look_tag(stare) == ""
print("ok")
