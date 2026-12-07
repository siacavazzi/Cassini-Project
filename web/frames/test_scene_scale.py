"""A movie's brightness scale follows its scene, on made-up tops: the track is never under a frame's own top (nothing
clips that the pass's white did not), has no step between frames, takes a one-frame flash out, and a pass of one
brightness keeps the pass's white to the bit (obs_mosaic.scene_track, followed, frame_whites, step_gains, brightened).
python web/frames/test_scene_scale.py (or pytest)"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import obs_mosaic as om  # noqa: E402

W = 0.468
# (Iapetus 049IA ORSHIRES001's wide-angle pass: dark terrain a tenth as bright as the ice of its last frames)
IAPETUS = [0.08, 0.08, 0.1, 0.1, 0.09, 0.1, 0.07, 0.06, 0.1, 0.08, 0.08, 0.09, 0.11, 0.2, 0.24, 0.33, 0.71, 1.0, 1.0]


def _frames(n, step=60.0, filters=("CL1/CL2",)):
    return [("p", f"F{k}", filters[k % len(filters)], 1000.0 + k * step, None, 0.0, 0.0, 0.0) for k in range(n)]


def test_track_is_never_under_a_top():
    rng = np.random.default_rng(1)
    for _ in range(200):
        tops = np.exp(rng.normal(0, 1.0, rng.integers(1, 60)))
        for so_far in (False, True):
            track = om.scene_track(tops, so_far=so_far)
            assert (track >= tops * (1 - 1e-9)).all()


def test_no_step_between_frames():
    tops = np.array(IAPETUS) * W
    track = om.scene_track(tops)
    steps = np.abs(np.diff(np.log(track)))
    # (a tenfold change of the scene spread over the frames round it: no frame over 1.7 times the one before)
    assert steps.max() < np.log(1.7), steps.max()
    assert np.abs(np.diff(np.log(tops))).max() > np.log(2.0)


def test_one_bright_frame_does_not_dim_its_neighbours():
    tops = [0.1] * 6 + [0.4] + [0.1] * 6
    track = om.scene_track(tops)
    assert np.allclose(np.delete(track, 6), 0.1) and np.isclose(track[6], 0.4)


def test_a_frame_whose_still_alone_is_dark_plays_as_its_neighbours():
    # (its still's white 20 times its neighbours' on the same rings: no bright frame, and no dark one among them)
    u = {"frames": _frames(40)}
    own = [(W * 0.04, W * 0.03)] * 40
    own[20] = (W * 0.9, W * 0.03)
    assert om.frame_whites(u, {"white": W, "gamma": 3.0}, own) == {}
    # (a frame that is bright by its own pixels is the pass's brightest scene: the others are followed, it is not)
    own[20] = (W * 0.9, W * 0.9)
    whites = om.frame_whites(u, {"white": W, "gamma": 3.0}, own)
    assert "F20" not in whites and len(whites) == 39 and all(w >= W * 0.04 for w in whites.values())


def test_so_far_never_falls():
    for seed in range(50):
        tops = np.exp(np.random.default_rng(seed).normal(0, 1.0, 25))
        assert (np.diff(om.scene_track(tops, 2, so_far=True)) >= -1e-12).all()
    tops = [1.0, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]
    assert np.allclose(om.scene_track(tops, so_far=True)[2:], om.scene_track(tops, so_far=True)[2])
    assert om.scene_track(tops)[-1] < 0.2


def test_a_pass_of_one_brightness_is_untouched():
    u = {"frames": _frames(30)}
    own = [W * v for v in np.linspace(0.63, 1.0, 30)]   # (drawn at 81% of white and over on gamma 2.2)
    assert om.frame_whites(u, {"white": W}, own) == {}
    assert om.step_gains(u, {"white": W}, own) == {}
    assert (om.followed(np.array(own), W) == W).all()


def test_a_dark_pass_of_one_brightness_is_untouched():
    # (every frame a third of the pass's white, as 078RI SPKFORM001's: the white is over them all, and stays)
    u = {"frames": _frames(30)}
    own = [W * 0.35] * 30
    assert om.frame_whites(u, {"white": W, "gamma": 3.0}, own) == {}
    assert om.step_gains(u, {"white": W, "gamma": 3.0}, own) == {}
    # (and with frames of sky among them, which have no top of their own)
    own = [W * 0.35] * 10 + [None] * 10 + [W * 0.35] * 10
    assert om.frame_whites(u, {"white": W, "gamma": 3.0}, own) == {}
    assert om.frame_whites(u, {"white": W, "gamma": 3.0}, [None] * 30) == {}


def test_a_dark_filter_is_no_dark_scene():
    # (a methane band's frames a twentieth of the continuum's, turn about: each filter is one brightness)
    u = {"frames": _frames(24, filters=("CB3", "MT3"))}
    own = [W * (1.0 if k % 2 == 0 else 0.05) for k in range(24)]
    assert om.frame_whites(u, {"white": W, "gamma": 1.5}, own) == {}
    assert om.step_gains(u, {"white": W, "gamma": 1.5}, own) == {}
    # (and a scene that dims is followed by both bands, the dim band no further than the bright one)
    own = [W * (1.0 if k % 2 == 0 else 0.05) * (0.1 if k < 12 else 1.0) for k in range(24)]
    whites = om.frame_whites(u, {"white": W, "gamma": 1.5}, own)
    assert "F0" in whites and "F1" in whites and "F22" not in whites and "F23" not in whites
    assert abs(whites["F2"] / whites["F3"] - 1) < 0.02
    gains = om.step_gains(u, {"white": W, "gamma": 1.5}, own)
    assert gains[2] > 3 and 23 not in gains


def test_a_grey_mosaic_is_not_held_by_another_filter_s_tile():
    u = {"frames": _frames(len(IAPETUS))}
    u["frames"][3] = u["frames"][3][:2] + ("GRN",) + u["frames"][3][3:]
    own = [W * v for v in IAPETUS]
    gains = om.step_gains(u, {"white": W}, own, drawn=["CL1/CL2"])
    assert gains[3] > 3 and gains[10] > 3 and om.step_gains(u, {"white": W}, own)[2] > 3 and 10 not in om.step_gains(u, {"white": W}, own)


def test_sky_frames_follow_their_neighbours():
    u = {"frames": _frames(len(IAPETUS))}
    own = [W * v for v in IAPETUS]
    whites = om.frame_whites(u, {"white": W}, own)
    own[5] = None
    assert abs(om.frame_whites(u, {"white": W}, own)["F5"] / whites["F5"] - 1) < 0.1


def test_the_lift_keeps_the_sky():
    x = np.linspace(0, 1, 2001)
    toe = 0.01
    shown = np.where(x <= toe, x * x / (2 * toe), x - toe / 2)
    out = om.scene_lift(shown, 4.0, toe)
    assert np.allclose(out[x <= toe], shown[x <= toe]) and (out >= shown - 1e-12).all() and (np.diff(out) >= 0).all()
    assert np.allclose(out[x > 0.5], 4.0 * (x[x > 0.5] - 4.0 * toe / 2))   # (as a white 4 times lower, a toe 4 times wider)
    assert np.allclose(om.scene_lift(shown, 4.0, 0.0), 4.0 * shown)


def test_dark_frames_get_a_white_of_their_own():
    u = {"frames": _frames(len(IAPETUS))}
    own = [W * v for v in IAPETUS]
    whites = om.frame_whites(u, {"white": W}, own)
    assert "F0" in whites and "F18" not in whites
    assert all(own[k] * (1 - 1e-6) <= whites.get(f"F{k}", W) <= W for k in range(len(own)))
    gains = om.step_gains(u, {"white": W}, own)
    assert gains[0] > 3 and len(u["frames"]) - 1 not in gains     # (the finished mosaic as it was)
    assert all(g <= om.SCENE_MOST for g in gains.values())
    assert all(gains.get(k, 1.0) >= gains.get(k + 1, 1.0) for k in range(len(own) - 1))


def test_brightened_keeps_black_and_never_darkens():
    rgba = np.zeros((1, 256, 4), np.uint8)
    rgba[0, :, :3] = np.arange(256)[:, None]
    rgba[..., 3] = 255
    out = om.brightened(rgba, 4.0, 1.5)
    assert out[0, 0, 0] == 0 and (out[..., :3] >= rgba[..., :3]).all() and (np.diff(out[0, :, 0].astype(int)) >= 0).all()
    assert om.brightened(rgba, 1.0, 1.5) is rgba


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
