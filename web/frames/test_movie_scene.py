"""A true movie's frames are brightened to follow their scene, on made-up tops: nothing clips that the pass's white
did not, a movie of one brightness is untouched, a dark filter is no dark scene, a flash does not dim or brighten its
neighbours, a change of scene is a cut and not eased into, and the evening takes out flashes alone where the scene leads
(obs_mosaic.movie_track, movie_followed, movie_led, frame_whites, frame_gains, chain_flashes).
python web/frames/test_movie_scene.py (or pytest)"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import obs_mosaic as om  # noqa: E402

W = 0.7


def _frames(n, step=60.0, filters=("CL1/CL2",), gaps=()):
    t, out = 1000.0, []
    for k in range(n):
        t += step * (20 if k in gaps else 1)
        out.append(("p", f"F{k}", filters[k % len(filters)], t, None, 0.0, 0.0, 0.0))
    return out


def _gains(tops, gamma=3.0, **kw):
    u = {"frames": _frames(len(tops), **kw)}
    note = {}
    g = om.frame_gains(u, {"white": W, "gamma": gamma}, [None if v is None else W * v for v in tops], note)
    return np.array([g.get(k, 1.0) for k in range(len(tops))]), note


def test_track_is_never_under_a_top():
    rng = np.random.default_rng(1)
    for _ in range(300):
        tops = np.exp(rng.normal(0, 1.5, rng.integers(1, 80)))
        track = om.movie_track(tops)
        # (a top the running median took for a flash is given back by hard, here the tops themselves)
        assert (track >= tops * (1 - 1e-9)).all()


def test_nothing_clips_and_nothing_is_dimmed():
    rng = np.random.default_rng(2)
    for _ in range(300):
        n = int(rng.integers(2, 60))
        tops = np.exp(-np.abs(rng.normal(0, 2.0, n)))
        tops[int(rng.integers(0, n))] = 1.0
        gamma = float(rng.choice([1.5, 2.2, 3.0]))
        g, _ = _gains(list(tops), gamma)
        assert (g >= 1.0).all() and (g * tops <= 1.006).all(), (list(tops), list(g))
        assert g.max() <= min(om.MOVIE_MOST, om.MOVIE_STEPS ** gamma) + 0.01


def test_a_movie_of_one_brightness_is_untouched():
    for tops in ([1.0] * 20, [0.9, 1.0, 0.95, 0.85, 1.0, 0.9] * 4, [0.6] * 5 + [1.0] * 10):
        g, note = _gains(tops)
        assert (g == 1.0).all() and not note["led"], tops


def test_a_dark_scene_is_brightened_and_a_bright_one_is_not():
    # (109RI MNRNGSHAD014: the rings at a hundredth of Saturn's lit limb, then the limb)
    tops = [0.012] * 12 + [1.0] * 8
    g, note = _gains(tops)
    assert note["led"] and (g[:12] > 10).all() and (g[12:] == 1.0).all()
    # (the frames before the limb are not held dark for it: a cut, not an easing; 120RH MUTUALEVE005)
    tops = [0.37] * 5 + [0.95] * 15
    g, _ = _gains(tops, 1.5)
    assert (g[:5] > 1.5).all() and np.ptp(g[:5]) < 1e-9 and (g[5:] == 1.0).all()


def test_a_flash_changes_nothing_round_it():
    base = [0.05] * 20
    flash = list(base)
    flash[9] = 1.0   # (one short exposure of the limb among ring frames)
    a, _ = _gains(base + [1.0] * 5)
    b, _ = _gains(flash + [1.0] * 5)
    keep = [k for k in range(25) if k != 9]
    assert np.allclose(a[keep], b[keep]) and b[9] == 1.0
    # (and one dark frame among bright ones is not brightened alone)
    tops = [1.0] * 10
    tops[4] = 0.02
    assert (_gains(tops)[0] == 1.0).all()


def test_a_dark_filter_is_no_dark_scene():
    # (a methane band's frames, a tenth as bright by their filter, among continuum frames of one scene)
    tops = [1.0, 0.1] * 10
    g, note = _gains(tops, filters=("CB2", "MT3"))
    assert (g == 1.0).all() and not note["led"]


def test_a_frame_of_sky_goes_with_its_neighbours():
    tops = [0.05, 0.05, None, 0.05, 0.05, 0.05] + [1.0] * 6
    g, _ = _gains(tops)
    assert g[2] == g[1] > 5
    # (a run of them between two scenes goes one way, with the brighter: none of it is brightened)
    tops = [1.0] * 6 + [None] * 6 + [0.05] * 6
    g, _ = _gains(tops)
    assert (g[:12] == 1.0).all() and g[14] > 5


def test_a_pause_starts_another_stretch():
    tops = [0.05] * 6 + [1.0] * 6
    g, _ = _gains(tops, gaps=(6,))
    assert np.ptp(g[:6]) < 1e-9 and g[0] > 5 and (g[6:] == 1.0).all()


def test_a_scene_is_three_pictures_of_one_filter():
    # (three colour sets with pauses between, the last with the pass's top: no set is a scene, none is brightened)
    tops = [0.07, 0.04, 0.08, 0.11, 0.06, 0.13, 1.0, 1.0, 1.0]
    g, _ = _gains(tops, filters=("RED", "GRN", "BL1"), gaps=(3, 6))
    assert (g == 1.0).all()
    g, _ = _gains(tops, filters=("RED", "GRN", "BL1"))
    assert (g == 1.0).all()
    # (six sets of a dark scene, then six of a bright one: scenes, as before)
    tops = [0.05] * 18 + [1.0] * 18
    g, _ = _gains(tops, filters=("RED", "GRN", "BL1"))
    assert (g[:15] > 5).all() and (g[18:] == 1.0).all()
    # (one filter: a stretch of three frames is a scene, of two is not)
    g, _ = _gains([0.05] * 3 + [1.0] * 6, gaps=(3,))
    assert (g[:3] > 5).all()
    g, _ = _gains([0.05] * 2 + [1.0] * 6, gaps=(2,))
    assert (g == 1.0).all()


def test_the_gain_moves_gently_within_a_scene():
    # (a slow fall into shadow: no frame over a third brighter or dimmer than the next as drawn)
    tops = list(np.exp(np.linspace(0, np.log(0.02), 40)))
    g, _ = _gains(tops)
    shown = (g * np.array(tops)) ** (1 / 3.0)
    assert (np.abs(np.diff(np.log(shown))) < np.log(1.35)).all()
    assert (np.diff(g) >= -1e-9).all()


def test_the_evening_takes_flashes_alone_where_the_scene_leads():
    u = {"kind": "movie", "movie": True}
    if om.frame_scaled(u):
        assert om.exposure_roll(u, {"frame_led": True}) == 0.0
        assert om.exposure_roll(u, {"frame_gain": {"3": 2.0}}) == 0.0
    assert om.exposure_roll(u, {}) == om.EXPOSURE_ROLL
    assert om.exposure_roll({"kind": "mosaic", "mosaic": True}, {"frame_led": True}) == om.EXPOSURE_ROLL
    # (a change of scene stays in the chain; one frame off its neighbours is the flash)
    logs = [0.0] * 8 + [-2.0] * 8
    logs[3] = 0.7
    out = om.chain_flashes(logs)
    assert abs(out[3] - 0.7) < 1e-9 and max(abs(v) for k, v in enumerate(out) if k != 3) < 1e-9


def test_the_tag_names_the_gains():
    assert om.movie_tag({}) == "" and om.movie_tag({"frame_gain": {}}) == ""
    a, b = om.movie_tag({"frame_gain": {"1": 2.0}}), om.movie_tag({"frame_gain": {"1": 2.5}})
    assert a.startswith(om.MOVIE_TAG) and a != b
    assert om.movie_tag({"frame_led": True}).startswith(om.MOVIE_TAG)


def test_the_gain_is_held_to_the_picture_as_drawn(tmp=None):
    import tempfile
    from PIL import Image
    d = tempfile.mkdtemp()

    def pic(level, name):
        a = np.zeros((64, 64, 4), np.uint8)
        a[..., 3] = 255
        a[8:56, 8:56, :3] = level
        path = os.path.join(d, name)
        Image.fromarray(a).save(path)
        return path
    lin = lambda x, g: (x / 255.0) ** g
    # (a dark picture takes the plan's gain; one the plan took for darker than it is drawn stops at MOVIE_MID)
    assert om.drawn_gain(4.0, [pic(40, "a.png")], 3.0) == 4.0
    g = om.drawn_gain(12.0, [pic(120, "b.png")], 3.0)
    assert 1.0 < g < 12.0 and abs(lin(120, 3.0) * g - lin(om.MOVIE_MID, 3.0)) < 0.02
    # (a picture at the middle or over is not brightened; one all highlights is eased down, never under MOVIE_HIGH)
    assert om.drawn_gain(5.0, [pic(int(om.MOVIE_MID), "c.png")], 3.0) == 1.0
    g = om.drawn_gain(1.0, [pic(245, "d.png")], 3.0)
    assert g < 1.0 and lin(245, 3.0) * g >= lin(om.MOVIE_HIGH[0], 3.0) * 0.98
    # (a colour set: by its brightest tile; no tile made: the plan's gain)
    assert om.drawn_gain(12.0, [pic(40, "e.png"), pic(120, "f.png")], 3.0) == om.drawn_gain(12.0, [pic(120, "g.png")], 3.0)
    assert om.drawn_gain(3.0, [os.path.join(d, "none.png")], 3.0) == 3.0
    # (never brightened past what the rule gives the top it is drawn with: a flat picture with its top at 80% of
    # white or over is left as it is, however dark the plan took it for)
    def two(low, high, name):
        a = np.zeros((64, 64, 4), np.uint8)
        a[..., 3] = 255
        a[8:56, 8:56, :3] = low
        a[8:20, 8:56, :3] = high
        path = os.path.join(d, name)
        Image.fromarray(a).save(path)
        return path
    assert om.drawn_gain(6.0, [two(90, 240, "h.png")], 2.2) == 1.0
    g = om.drawn_gain(12.0, [two(90, 125, "i.png")], 2.2)
    assert 1.0 < g < lin(om.MOVIE_MID, 2.2) / lin(90, 2.2) and lin(125, 2.2) * g < 0.75
    # (a picture with white in it is not eased down, nor is any picture of its run: the highlights pictures either
    # side, one after another; past a picture that is not all highlights the white one is no part of the run)
    white, high, low = two(250, 255, "j.png"), pic(242, "k.png"), pic(120, "l.png")
    assert om.drawn_gain(1.0, [white], 3.0) == 1.0
    alone = om.drawn_gain(1.0, [high], 3.0)
    assert alone < 1.0
    assert om.drawn_gain(1.0, [high], 3.0, ([[high], [high], [white]], [])) == 1.0
    assert om.drawn_gain(1.0, [high], 3.0, ([], [[high], [white]])) == 1.0
    assert om.drawn_gain(1.0, [high], 3.0, ([[high], [low], [white]], [[low], [white]])) == alone


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
