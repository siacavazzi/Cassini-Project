"""A mosaic as it builds is as bright as what it holds so far, on made-up tops: the scene's white so far is never under
a tile's own top (nothing clips that the pass's white did not), never falls, has no step between pictures, and a
mosaic of one brightness is the same picture to the bit (obs_mosaic.scene_track, followed, eased, step_gains,
brightened, scene_lift).
python web/frames/test_scene_scale.py (or pytest)"""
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


def test_track_is_never_under_a_top_and_never_falls():
    rng = np.random.default_rng(1)
    for _ in range(200):
        tops = np.exp(rng.normal(0, 1.0, rng.integers(1, 60)))
        track = om.scene_track(tops)
        assert (track >= tops * (1 - 1e-9)).all()
        assert (np.diff(track) >= -1e-12).all()
    # (a bright first tile stays in the picture: the tiles after it are never shown brighter than with it)
    tops = [1.0, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]
    assert np.allclose(om.scene_track(tops), 1.0)


def test_no_step_between_pictures():
    # (whatever the tiles and the pass's gamma: no picture over STEP_MOST times the next as drawn, the gain never
    # rises, and no picture is brighter than its tiles allow)
    rng = np.random.default_rng(2)
    for _ in range(300):
        n = int(rng.integers(2, 40))
        tops = W * np.exp(-np.abs(rng.normal(0, 2.0, n)))
        tops[int(rng.integers(0, n))] = W
        gamma = float(rng.choice([1.5, 2.2, 3.0]))
        gains = om.step_gains({"frames": _frames(n)}, {"white": W, "gamma": gamma}, list(tops))
        seq = np.array([gains.get(k, 1.0) for k in range(n)])
        assert (np.diff(seq) <= 1e-9).all()
        assert (seq[:-1] / seq[1:]).max() ** (1 / gamma) <= om.STEP_MOST * 1.01, (list(tops), gamma, list(seq))
        assert (seq * np.maximum.accumulate(tops) <= W * 1.006).all()
    # (the planet's tile among a ring mosaic's, 033RI TEMPU50MP001: without the easing one step of 1.9 times as drawn)
    tops = [W * v for v in (0.07, 0.057, 0.044, 0.044, 1.0, 0.039, 0.034, 0.037, 0.063)]
    gains = om.step_gains({"frames": _frames(len(tops))}, {"white": W, "gamma": 3.0}, tops)
    assert gains[1] > 5 and gains[3] > 1.5 and 4 not in gains
    # (a mosaic that starts on a dim tile or two, the limb end of a strip across Saturn, is not brightened for two
    # pictures and brought down again; from three dim tiles on it is)
    u = {"frames": _frames(12)}
    assert om.step_gains(u, {"white": W, "gamma": 1.5}, [W * 0.2, W * 0.3] + [W] * 10) == {}
    assert om.step_gains(u, {"white": W, "gamma": 1.5}, [W * 0.2] * 3 + [W] * 9)[0] > 2
    # (and the gains before a far-off brighter tile are not dimmed for it)
    gains = om.step_gains({"frames": _frames(len(IAPETUS))}, {"white": W}, [W * v for v in IAPETUS])
    assert gains[3] == gains[8] and gains[3] > 5


def test_a_tile_whose_still_alone_is_bright_does_not_dim_the_picture():
    # (one tile's still white 9 times its neighbours' on the same ground: the picture is as bright with it as without)
    own = [(W * 0.1, W * 0.1)] * 6 + [(W * 0.9, W * 0.1)] + [(W * 0.1, W * 0.1)] * 3 + [(W, W)] * 3
    plain = [(W * 0.1, W * 0.1)] * 10 + [(W, W)] * 3
    u = {"frames": _frames(len(own))}
    assert om.step_gains(u, {"white": W}, own) == om.step_gains(u, {"white": W}, plain)
    # (a tile bright by its own pixels stays in the picture from there on)
    own[6] = (W * 0.9, W * 0.9)
    gains = om.step_gains(u, {"white": W}, own)
    assert gains[1] > 3 and 6 not in gains and 9 not in gains


def test_a_mosaic_of_one_brightness_is_untouched():
    u = {"frames": _frames(30)}
    own = [W * v for v in np.linspace(0.63, 1.0, 30)]   # (drawn at 81% of white and over on gamma 2.2)
    assert om.step_gains(u, {"white": W}, own) == {}
    assert (om.followed(np.array(own), W) == W).all()
    # (every tile a third of the pass's white, as 078RI SPKFORM001's frames: the white is over them all, and stays)
    assert om.step_gains(u, {"white": W, "gamma": 3.0}, [W * 0.35] * 30) == {}
    # (and with tiles of sky among them, which have no top of their own)
    own = [W * 0.35] * 10 + [None] * 10 + [W * 0.35] * 10
    assert om.step_gains(u, {"white": W, "gamma": 3.0}, own) == {}
    assert om.step_gains(u, {"white": W, "gamma": 3.0}, [None] * 30) == {}
    assert om.may_follow({"white": W, "gamma": 2.2}, [W * 0.63, W]) is False
    assert om.may_follow({"white": W, "gamma": 2.2}, [W * 0.5, W]) is True


def test_a_dark_filter_is_no_dark_scene():
    # (a methane band's tiles a twentieth of the continuum's, turn about: each filter is one brightness)
    u = {"frames": _frames(24, filters=("CB3", "MT3"))}
    own = [W * (1.0 if k % 2 == 0 else 0.05) for k in range(24)]
    assert om.step_gains(u, {"white": W, "gamma": 1.5}, own) == {}
    # (and a scene that brightens is followed by both bands)
    own = [W * (1.0 if k % 2 == 0 else 0.05) * (0.1 if k < 12 else 1.0) for k in range(24)]
    gains = om.step_gains(u, {"white": W, "gamma": 1.5}, own)
    assert gains[2] > 3 and 23 not in gains


def test_a_grey_mosaic_is_not_held_by_another_filter_s_tile():
    u = {"frames": _frames(len(IAPETUS))}
    u["frames"][3] = u["frames"][3][:2] + ("GRN",) + u["frames"][3][3:]
    own = [W * v for v in IAPETUS]
    gains = om.step_gains(u, {"white": W}, own, drawn=["CL1/CL2"])
    assert gains[3] > 3 and gains[10] > 3 and om.step_gains(u, {"white": W}, own)[0] > 3 and 10 not in om.step_gains(u, {"white": W}, own)


def test_a_tile_of_sky_is_brightened_with_the_picture():
    u = {"frames": _frames(len(IAPETUS))}
    own = [W * v for v in IAPETUS]
    gains = om.step_gains(u, {"white": W}, own)
    own[5] = None
    assert abs(om.step_gains(u, {"white": W}, own)[5] / gains[5] - 1) < 0.1


def test_the_lift_keeps_the_sky():
    x = np.linspace(0, 1, 2001)
    toe = 0.01
    shown = np.where(x <= toe, x * x / (2 * toe), x - toe / 2)
    out = om.scene_lift(shown, 4.0, toe)
    assert np.allclose(out[x <= toe], shown[x <= toe]) and (out >= shown - 1e-12).all() and (np.diff(out) >= 0).all()
    assert np.allclose(out[x > 0.5], 4.0 * (x[x > 0.5] - 4.0 * toe / 2))   # (as a white 4 times lower, a toe 4 times wider)
    assert np.allclose(om.scene_lift(shown, 4.0, 0.0), 4.0 * shown)


def test_the_dark_start_of_a_mosaic_is_brightened_and_its_end_is_not():
    u = {"frames": _frames(len(IAPETUS))}
    own = [W * v for v in IAPETUS]
    gains = om.step_gains(u, {"white": W}, own)
    assert gains[0] > 3 and len(u["frames"]) - 1 not in gains     # (the finished mosaic as it was)
    assert all(1.0 < g <= om.SCENE_MOST for g in gains.values())
    assert all(gains.get(k, 1.0) >= gains.get(k + 1, 1.0) for k in range(len(own) - 1))
    # (never past what the picture so far holds: its own top is not over the finished mosaic's white)
    assert all(g * own[k] <= W * (1 + 1e-6) for k, g in gains.items())
    assert om.step_gains({"frames": _frames(1)}, {"white": W}, [W * 0.1]) == {}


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
