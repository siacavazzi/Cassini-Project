"""A movie led by its scene (obs_mosaic.frame_gains, picture_lift) is drawn on this computer as any movie is
(steady-local.html): its steady table is local, each frame's own picture (the page's planes: steady 0, exposure 0,
alone) comes with the picture's gain already on it, and that picture moved to its stabilized place and put through
the page's exposure table is the frame the server draws stabilized and exposure-normalized, pixel for pixel. The page's
gains on the pass's chain (its flashes alone, roll 0) are the server's. A colour set whose frames, each drawn alone,
are not all brightened as the set is goes to the server (the table's "server"). A trail's older pictures are each
brightened as their own frame is, so the page's trail of the frames' own pictures is the server's. Synthetic passes as web/test_steady_local.py.
Run: python web/test_scene_local.py"""
import os as _os; _os.environ["CASSINI_SUBPIXEL"] = "0"
import sys; import os; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "frames"), os.path.dirname(HERE)]
import json, subprocess, tempfile  # noqa: E402
import numpy as np  # noqa: E402
import atexit, glob, shutil  # noqa: E402
_name = os.path.splitext(os.path.basename(__file__))[0]
for _old in glob.glob(os.path.join(tempfile.gettempdir(), f"{_name}_*_*")):
    try:
        os.kill(int(os.path.basename(_old)[len(_name) + 1:].split("_")[0]), 0)
    except ProcessLookupError:
        shutil.rmtree(_old, True)
    except (ValueError, IndexError, PermissionError):
        pass
tempfile.tempdir = tempfile.mkdtemp(prefix=f"{_name}_{os.getpid()}_")
os.environ["TMPDIR"] = tempfile.tempdir
atexit.register(shutil.rmtree, tempfile.tempdir, True)
import cv2  # noqa: E402
from PIL import Image  # noqa: E402
import calibration  # noqa: E402
import obs_mosaic as om  # noqa: E402
om._raw_pointing = lambda u: False
om.auto_steady = lambda u, cache: False   # (served at SPICE's places, so the planes are steady 0)

rng = np.random.default_rng(11)
field = cv2.GaussianBlur(rng.random((2200, 1400)).astype(np.float32), (0, 0), 5)
field = (field - field.min()) / (field.max() - field.min())
S, N, DARK = 500, 30, 14
cache = tempfile.mkdtemp()
scale = {"blacks": {}, "white": 1, "gamma": 2.2, "balance": {"RED": 1.0, "GRN": 1.0, "BL1": 1.0}}
truth = [(300 + 6.0 * n, 400 + 2.0 * n) for n in range(N)]
spice = [[x + rng.uniform(-9, 9), y + rng.uniform(-9, 9)] for x, y in truth]


def make(name, filters, level, gains, colour, grey):
    """A movie pass of N frames (its tiles and plan written as the cache keeps them) with the plan's frame gains."""
    fr = [(f"{name}{n}", f"N{1600000000 + 1000000 * len(name) + 30 * n}_1", filters[n % len(filters)], 30.0 * n, 600, 0, 0, 1e6)
          for n in range(N)]
    u = {"key": ("MIMAS", "ISS_TEST_" + name.upper(), "N", 0), "frames": fr, "z": 1e6, "movie": True, "mosaic": False,
         "track": False, "kind": "movie", "last": fr[-1][3]}
    d, TD = om.folder(u, cache), om._tiles(u, cache, scale)
    os.makedirs(TD, exist_ok=True)
    for n, (x, y) in enumerate(truth):
        crop = cv2.warpAffine(field, np.float32([[1, 0, x], [0, 1, y]]), (S, S), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP)
        im = np.zeros((S, S, 4), np.uint8)
        im[..., 3] = 255
        im[..., :3] = np.clip(crop * level(n), 0, 255).astype(np.uint8)[..., None]
        Image.fromarray(im).save(f"{TD}/{n}.png")
        json.dump({"n": n, "id": fr[n][1], "filter": fr[n][2], "t": fr[n][3], "offset": spice[n], "box": [-S / 2, -S / 2, S, S]},
                  open(f"{TD}/{n}.json", "w"))
    json.dump({"key": list(u["key"]), "display_scale": scale, "angle": 0, "footprint": [0, 0, 1800, 1100], "fixed": True,
               "view": [1800, 1100], "k": 1, "colour": colour, "grey": grey, "whole": False,
               "frame_gain": {str(n): g for n, g in gains.items()}, "frame_led": True}, open(os.path.join(d, om.PLAN_FILE), "w"))
    return u


# one filter: a dark scene (a flash at frame 6), then a bright one; the dark frames brightened, eased toward the cut
u = make("s", ["CL1"], lambda n: (28 * (1.5 if n == 6 else 1.0)) if n < DARK else 150 * (1.2 if n == 20 else 1.0),
         {n: round(3.0 - 0.1 * n, 2) for n in range(DARK)}, None, "CL1")

page = open(os.path.join(HERE, "cassini-os", "src", "steady-local.html")).read()
script = page[page.index("<script>") + 8:page.index("</script>")]
SMOOTHS, EXPOSURES = (12,), (2, 8, 30)


def in_node(table):
    js = ("const window = {};\n" + script + "\nconst M = window.cassiniSteadyMath(), t = " + json.dumps(table) + ";\n"
          "const out = {};\nfor (const s of " + json.dumps(SMOOTHS) + ") { const p = M.places(t, s); "
          "out[s] = { shifts: t.n.map((_, a) => M.shift(t, p, a, null)) }; }\n"
          "out.gains = {}; for (const x of " + json.dumps(EXPOSURES) + ") out.gains[x] = M.gains(t.exposure, x);\n"
          "out.luts = {}; for (const x of " + json.dumps(EXPOSURES) + ") { out.luts[x] = {}; for (const [n, g] of Object.entries(out.gains[x])) "
          "out.luts[x][n] = Array.from(M.lut(g, t.exposure.gamma)); }\n"
          "console.log(JSON.stringify(out));")
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


def moved(a, dx, dy):
    out = np.zeros_like(a)
    H, W = a.shape[:2]
    out[max(dy, 0):H + min(dy, 0), max(dx, 0):W + min(dx, 0)] = a[max(-dy, 0):H - max(dy, 0), max(-dx, 0):W - max(dx, 0)]
    return out


with calibration.looking("balanced"):
    p = om.plan(u, cache)
    assert om.frame_scaled(u) and p.get("frame_led") and p.get("frame_gain"), "the pass is not scene-led"
    om.steady_chain(u, cache)
    om.exposure_chain(u, cache, None, False, True, 0)
    table = om._steady_table(u, 0, cache, True, False)
    assert table.get("local") and table["exposure"] and table["exposure"]["local"], {k: table.get(k) for k in ("local", "exposure")}
    assert table["exposure"]["roll"] == 0.0, table["exposure"]["roll"]
    # (the frames' own pictures are brightened: the dark scene's by the plan's gain held to the tile as drawn)
    lifts = {n: om.picture_lift(u, cache, p, [n]) for n in table["n"]}
    assert all(lifts[n] > 1.0 for n in range(DARK - 4)) and all(lifts[n] == 1.0 for n in range(DARK, N)), lifts
    lifted = np.asarray(om.movie_frame(u, 2, cache, colour=False, centre=True)[0])
    tile2 = np.asarray(Image.open(os.path.join(om._tiles(u, cache, scale), '2.png')))
    assert int(lifted[..., :3].max()) > 1.3 * int(tile2[..., :3].max()), "frame 2's own picture is not brightened"
    got = in_node(table)
    done, gained = 0, 0
    for x in EXPOSURES:
        gains = got["gains"][str(x)]
        # the page's evening of the pass's chain (flashes alone, no roll) is the server's
        assert gains == {str(n): g for n, g in om.exposure_gains(u, cache, None, x, False, True, 0).items()}, x
        gained += sum(g != 1.0 for g in gains.values())
        for s in (0,) + SMOOTHS:
            for a, n in enumerate(table["n"]):
                # the page: the frame's own picture (what the pre-build keeps), moved, through its exposure table
                A = np.asarray(om.movie_frame(u, n, cache, colour=False, centre=True)[0])
                B = np.asarray(om.movie_frame(u, n, cache, colour=False, centre=True, steady=s, exposure=x)[0])
                dx, dy = got[str(s)]["shifts"][a] if s else (0, 0)
                C = moved(A, dx, dy)
                C[..., :3] = np.array(got["luts"][str(x)][str(n)], np.uint8)[C[..., :3]]
                have = C[..., 3] > 0
                assert (C == B)[have].all(), (x, s, n, lifts[n], gains[str(n)])
                done += 1
    assert gained, "no frame evened: the chain has no flash"
    print(f"one filter: {sum(v != 1.0 for v in lifts.values())} of {N} frames brightened to their scene; the page's gains equal "
          f"the server's ({gained} gained over smoothing {EXPOSURES}); {done} pictures moved and gained by the page equal the "
          f"server's stabilized (0, {SMOOTHS[0]}), exposure-normalized frames pixel for pixel")

    # a trail: the earlier frames' own pictures (each with its own gain, 3.0 down to 1.7 then 1), moved, with the
    # newest's exposure gain, blended under the newest by the page (trailOf, blendTrail) is the server's trail
    T, tmp, cases = 3, tempfile.mkdtemp(), []
    order = json.loads(subprocess.run(["node", "-e", "const window = {};\n" + script + "\nconst M = window.cassiniSteadyMath(), t = "
                                       + json.dumps(table) + f";\nconsole.log(JSON.stringify(t.n.map(n => M.trailOf(t, n, {T}))));"],
                                      capture_output=True, text=True, check=True).stdout)
    for s, x in ((0, 0), (12, 8)):
        gains = got["gains"][str(x)] if x else {}
        for a, n in enumerate(table["n"]):
            strip, k = None, 0
            for j in order[a] + [n]:
                A = np.asarray(om.movie_frame(u, j, cache, colour=False, centre=True)[0])
                dx, dy = got[str(s)]["shifts"][table["n"].index(j)] if s else (0, 0)
                C = moved(A, dx, dy)
                gone = moved(np.ones(A.shape[:2], np.uint8), dx, dy) == 0
                strip = gone if strip is None else strip | gone
                if gains.get(str(n), 1.0) != 1.0:
                    C[..., :3] = np.array(got["luts"][str(x)][str(n)], np.uint8)[C[..., :3]]
                C.tofile(f"{tmp}/{len(cases)}_{k}.bin")
                k += 1
            im, rep = om.movie_frame(u, n, cache, trail=T, colour=False, centre=True, steady=s, exposure=x)
            assert rep.get("trail", 0) == k - 1, (s, x, n, rep.get("trail"), k - 1)
            cases.append((s, x, n, k, strip, np.asarray(im), {lifts[j] for j in order[a] + [n]}))
    js = ("const window = {};\n" + script + "\nconst M = window.cassiniSteadyMath(), fs = require('fs');\n"
          "const L = " + json.dumps([c[3] for c in cases]) + ";\n"
          "L.forEach((k, i) => { const P = []; for (let q = 0; q < k; q++) P.push(new Uint8ClampedArray(fs.readFileSync('" + tmp + "/' + i + '_' + q + '.bin')));"
          " fs.writeFileSync('" + tmp + "/' + i + '.out', M.blendTrail(P.slice(0, -1), P[k - 1])); });")
    with open(f"{tmp}/trail.js", "w") as fh:
        fh.write(js)
    subprocess.run(["node", f"{tmp}/trail.js"], check=True)
    mixed = 0
    for i, (s, x, n, k, strip, B, own) in enumerate(cases):
        out = np.fromfile(f"{tmp}/{i}.out", np.uint8).reshape(B.shape)
        assert (out == B)[~strip].all(), (s, x, n, sorted(own))
        mixed += len(own) > 1
    assert mixed > 10, mixed
    shutil.rmtree(tmp, True)
    print(f"trail: {len(cases)} trailed frames (trail {T}, (0, 0) and (12, 8)), {mixed} over pictures brightened apart: the page's "
          f"trail equals the server's pixel for pixel but in the strip a move uncovers")

    # a colour pass (RED, GRN, BL1 sets): sets whose frames are brightened alike are the page's; a set with frames
    # brightened apart (the plan's gain eases across it) is the server's picture, by the least of its frames' gains
    FILTERS = ["RED", "GRN", "BL1"]
    even = {n: 2.5 for n in range(9)}
    apart = {n: round(2.5 - 0.12 * (n - 8), 2) for n in range(9, 15)}
    u2 = make("c", FILTERS, lambda n: {"RED": 210, "GRN": 170, "BL1": 120}[FILTERS[n % 3]] * (0.2 if n < 15 else 1.0),
              {**even, **apart}, FILTERS, "MT3")
    p2 = om.plan(u2, cache)
    om.steady_chain(u2, cache)
    om.exposure_chain(u2, cache, None, True, True, 0)
    t2 = om._steady_table(u2, 0, cache, True, True)
    assert t2.get("local") and t2["sets"], t2.get("local")
    tile_of = lambda j: om.tile(u2, j, cache, p2["display_scale"])
    not_shown = lambda j: om.unfit(u2["frames"], j, tile_of)
    alike, unlike = [], []
    for m in t2["n"]:
        s, set_of, tinted = om.shown_of(u2, p2, m, not_shown, tile_of)
        if not set_of or tinted:
            continue
        js = list(set_of.values())
        own = {om.picture_lift(u2, cache, p2, [j]) for j in js}
        (alike if own == {om.picture_lift(u2, cache, p2, js)} else unlike).append(m)
    assert alike and unlike, (alike, unlike)
    assert all(m in t2["server"] for m in unlike) and not any(m in t2["server"] for m in alike), (t2["server"], alike, unlike)
    # and the sets brightened alike: the page's mix (setPicture) of their frames' own pictures, an exposure gain over 1
    # on each and one under 1 on the mix, is the server's colour picture (a level apart at most: BLAS's rounding)
    got2 = in_node(t2)
    tmp, cases = tempfile.mkdtemp(), []
    for x in (0, 8):
        for m in alike:
            recipe = t2["sets"]["by"].get(str(m))
            if not recipe or len(recipe) < 3:
                continue
            g = got2["gains"][str(x)].get(str(m), 1.0) if x else 1.0
            for q, j in enumerate(recipe):
                C = np.asarray(om.movie_frame(u2, j, cache, colour=False, centre=True)[0]).copy()
                if g > 1.0:
                    C[..., :3] = np.array(got2["luts"][str(x)][str(m)], np.uint8)[C[..., :3]]
                C.tofile(f"{tmp}/{len(cases)}_{q}.bin")
            cases.append((x, m, g, np.asarray(om.movie_frame(u2, m, cache, colour=True, centre=True, exposure=x)[0])))
    assert len(cases) > 20 and any(c[2] != 1.0 for c in cases), len(cases)
    js = ("const window = {};\n" + script + "\nconst M = window.cassiniSteadyMath(), fs = require('fs'), c = " + json.dumps(t2["sets"])
          + ", G = " + json.dumps([float(c[2]) for c in cases]) + ";\n"
          f"for (let i = 0; i < {len(cases)}; i++) {{ const P = [0, 1, 2].map(q => new Uint8ClampedArray(fs.readFileSync('{tmp}/' + i + '_' + q + '.bin')));"
          f" fs.writeFileSync('{tmp}/' + i + '.out', M.setPicture(P, c, {cases[0][3].shape[1]}, G[i], {json.dumps(t2['exposure']['gamma'])})); }}")
    with open(f"{tmp}/mix.js", "w") as fh:
        fh.write(js)
    subprocess.run(["node", f"{tmp}/mix.js"], check=True)
    off = total = 0
    for i, (x, m, g, B) in enumerate(cases):
        out = np.fromfile(f"{tmp}/{i}.out", np.uint8).reshape(B.shape)
        diff = np.abs(out.astype(int) - B.astype(int))
        assert diff.max() <= 1, (x, m, g, int(diff.max()))
        off, total = off + int((diff > 0).sum()), total + diff.size
    assert off <= total * 1e-6, (off, total)
    print(f"colour: {len(cases)} sets mixed by the page equal the server's colour pictures ({off} values of {total} a level apart)")
    print(f"colour: {len(alike)} sets with frames brightened alike are the page's, {len(unlike)} brightened apart are the server's")

print("ok")
