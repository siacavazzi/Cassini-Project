"""A pass whose body fills its frames (Titan's maps) is stretched no further than a still of its frames: black no
higher than the still's floor black (FLOOR_SHARE of the floor, at most FLOOR_GAIN times the contrast). 195TI REGMAP001's
NAC frames were black at 0.053 I/F under a top of 0.075, 3.4 times the still's stretch, and their grain, specks and
line bands came up. Run: python web/test_movie_filled_stretch.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import calibration  # noqa: E402
import obs_mosaic as om  # noqa: E402


def test_filled_titan_not_overstretched():
    low, top = 0.0526, 0.0745                        # 195TI REGMAP001 CB3: its 1st and 99.5th percentiles
    black = om.filled_black(low, top)
    assert black <= calibration.FLOOR_SHARE * low + 1e-12, black
    assert top / (top - black) <= calibration.FLOOR_GAIN + 1e-9, top / (top - black)


def test_contrasty_frames_keep_their_low():
    # a frame with real dark parts (a crescent's night side at 0.001 under a top of 0.5) keeps its 1st percentile
    assert om.filled_black(0.001, 0.5) == min(0.001, calibration.FLOOR_SHARE * 0.001)
    assert om.filled_black(-0.001, 0.5) == -0.001


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
