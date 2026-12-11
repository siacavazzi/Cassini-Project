"""
Mosaic checks: a mosaic movie that lacks a panel most of the time (missing_panel: two tiles of its raster drawn in
one slot, so each lap's second one takes the first one's place), and a pass that is not built as the kind of pass it
should be (not_mosaic: a mosaic drawn as a movie or a stare).

old_lap_strips: a mosaic movie's picture holding pixels of copies its layout has replaced (strips of earlier laps
along the picture's edges), measured on the pictures made in frame order, as the build makes them.
slots_apart: a mosaic movie's slot that holds two tiles of the raster, or two places a lap apart.
"""
from bench_checks import Result, check

TWICE = 2   # a pair of pointings the camera steps straight between this often is two tiles of the raster, not a drift


@check("missing_panel", kinds=("mosaic", "mosaic_movie"), default=True, owner="mosaic thread", worse_by=0.0,
       about="a mosaic movie with a panel missing most of the time: two tiles of the raster share one slot "
             "(Sam 11-18, 2017-09-08 north pole map)")
def missing_panel(p, limit=0):
    """The pairs of pointings, a tile's step or more apart, that the camera steps straight between lap after lap
    (two tiles) but that the commit's slots draw as one (the newer wipes the older out). Kept at build time from the
    pass's pointings by the collect hook."""
    got = p.collected("missing_panel")
    if got and got.get("kind") is not None and got["kind"] != "mosaic_movie":
        return Result(0, limit, True, f"a {got['kind']}, not a mosaic movie: one slot a tile")
    if not got or got.get("pairs") is None:
        return Result(None, limit, False, "no slots kept for this pass (the collect hook found no mosaic movie)")
    pairs = got["pairs"]
    n = len(pairs)
    return Result(n, limit, n <= limit,
                  f"{n} pairs of tiles the camera steps between {TWICE}+ times drawn in one slot "
                  f"({got['slots']} slots for {got['pointings']} pointings)",
                  where=", ".join(f"{f} {a}/{b}" for f, a, b in pairs[:4]) or None, judged=got.get("steps"))


@missing_panel.collect
def _slots(ctx):
    """With the commit's own code: the pass's pointings (frames a tile's step apart, mosaic.min_step, from the geometry
    the pass holds), the steps between them in time order, and which of those pairs the commit's slots merge."""
    u = ctx.unit
    if u is None:
        return None
    if u.get("kind") != "mosaic_movie" or not u.get("z"):
        return {"kind": u.get("kind"), "pairs": None}
    import collections
    import mosaic
    step = mosaic.min_step * ctx.om.FRAME
    slots = ctx.om.slots(u)
    # each filter's pointings on their own, and the steps between one frame of a filter and its next: a scan that
    # creeps while it takes its filters (the camera riding a UVIS slew, 000SA AURORAA011: six filters a third of a
    # frame apart at each of two places) puts each filter somewhere else at one place, and stepping from one
    # filter's frame to the next filter's is that creep, not a step between tiles of the raster
    seen, pointing = collections.defaultdict(list), []
    for fr in u["frames"]:
        x, y, z = fr[5:8]
        if not z:
            pointing.append(None)
            continue
        f = fr[2]
        pt = (-x * z / u["z"], -y * z / u["z"])
        # the nearest pointing of the filter seen so far within a tile's step, else a new one (the newest copy: a
        # drift is followed)
        best = None
        for i, q in enumerate(seen[f]):
            d = max(abs(pt[0] - q[0]), abs(pt[1] - q[1]))
            if d < step and (best is None or d < best[0]):
                best = (d, i)
        if best is None:
            seen[f].append(pt)
            pointing.append((f, len(seen[f]) - 1))
        else:
            seen[f][best[1]] = pt
            pointing.append((f, best[1]))
    stepped, wiped, prev = collections.Counter(), collections.Counter(), {}
    for j, at in enumerate(pointing):
        if at is None:
            continue
        f, i = at
        before = prev.get(f)
        if before is not None and i != before[0]:
            pair = (f, min(i, before[0]), max(i, before[0]))
            stepped[pair] += 1
            # the step lands in the slot the filter's frame before it is in: the newer tile takes the older one's place
            if slots[j] is not None and slots[j] == before[1]:
                wiped[pair] += 1
        prev[f] = (i, slots[j])
    pairs = sorted(q for q, k in stepped.items() if k >= TWICE and wiped[q] >= TWICE)
    return {"kind": "mosaic_movie", "pairs": [list(q) for q in pairs], "pointings": max((len(v) for v in seen.values()), default=0),
            "slots": len({s for s in slots if s is not None}), "steps": sum(stepped.values())}


STRIP_SAMPLES = 8   # whole-lap pictures looked at (the last ones: the strips pile up lap after lap)
STRIP_PAD = 0.012   # of the picture's width: a tile's soft edge and a pixel's rounding, taken as the tile's own
STRIP_LIT = 10      # levels: lit


@check("old_lap_strips", kinds=("mosaic", "mosaic_movie"), default=True, owner="mosaic leftovers thread", worse_by=0.25,
       about="a mosaic movie keeping strips of earlier laps beside its newest panels (Sam 12-10: 'we leave previous "
             "panels in and it causes the mosaic to look kind of chopped', 2017-09-08 north pole map)")
def old_lap_strips(p, limit=0.3):
    """The share (%) of a mosaic movie picture's lit pixels that lie outside every tile its layout draws: what an
    earlier copy of a place left when a new copy, a little way off, was drawn over the old picture. The worst of the
    pass's last whole-lap pictures, each made after every picture before it (the collect hook)."""
    got = p.collected("old_lap_strips")
    if got and got.get("kind") is not None and got["kind"] != "mosaic_movie":
        return Result(0, limit, True, f"a {got['kind']}, not a mosaic movie")
    if not got or not got.get("frames"):
        return Result(None, limit, False, "no mosaic movie pictures measured (the collect hook made none)")
    worst = max(got["frames"], key=lambda r: r[1])
    return Result(worst[1], limit, worst[1] <= limit,
                  f"{worst[1]}% of frame {worst[0] + 1}'s lit pixels lie outside the tiles it draws "
                  f"({len(got['frames'])} whole-lap pictures of {got['pictures']} made in order)",
                  where=f"frame {worst[0] + 1}", values={str(n + 1): v for n, v in got["frames"]}, judged=len(got["frames"]))


@old_lap_strips.collect
def _strips(ctx):
    """With the commit's own code: every picture of the mosaic movie made in frame order (as the build makes them,
    so each is drawn the way a visitor gets it), then on the last STRIP_SAMPLES whole-lap pictures the lit pixels
    outside the tiles the commit's layout draws there."""
    import io
    import numpy as np
    from PIL import Image
    u, om = ctx.unit, ctx.om
    if u is None:
        return None
    if u.get("kind") != "mosaic_movie":
        return {"kind": u.get("kind"), "frames": None}
    frames, pics = u["frames"], {}
    ends = [n for n in om.lap_ends(u)]
    subs = set(om.sub_movies(u)) if hasattr(om, "sub_movies") else set()
    ends = [n for n in ends if n not in subs][-STRIP_SAMPLES:] or [len(frames) - 1]
    for n, fr in enumerate(frames):
        res = om.rolling_webp(fr[1], ctx.size, ctx.cache, 1, wait=True)
        if n in ends and res and res[0]:
            pics[n] = bytes(res[0])
    out = []
    for n in ends:
        made = om.rolling_layout(u, n, ctx.cache)
        if not made or n not in pics:
            continue
        _, tiles, rect = made[:3]
        im = np.asarray(Image.open(io.BytesIO(pics[n])).convert("RGB"))
        H, W = im.shape[:2]
        k, pad = W / rect[2], STRIP_PAD * W
        own = np.zeros((H, W), bool)
        for t in tiles:
            if not t.get("drawn") or "offset" not in t:
                continue
            x0 = (t["offset"][0] + t["box"][0] - rect[0]) * k
            y0 = (t["offset"][1] + t["box"][1] - rect[1]) * k
            x1, y1 = x0 + t["box"][2] * k, y0 + t["box"][3] * k
            own[max(0, int(y0 - pad)):max(0, int(y1 + pad) + 1), max(0, int(x0 - pad)):max(0, int(x1 + pad) + 1)] = True
        lit = im.max(axis=2) >= STRIP_LIT
        out.append([n, round(100.0 * float((lit & ~own).sum()) / max(1, int(lit.sum())), 3)])
    return {"kind": "mosaic_movie", "frames": out, "pictures": len(frames)}


@check("slots_apart", kinds=("mosaic", "mosaic_movie"), default=True, owner="mosaic leftovers thread", worse_by=0.0,
       about="a mosaic movie showing fewer panels than a lap took, or a panel jumping from place to place: one slot "
             "holding two tiles of the raster (Sam 12-10: 'some of them are like 3 panels')")
def slots_apart(p, limit=0):
    """How many of the pass's slots do not hold together: the camera steps a quarter of a frame or more straight from
    one frame of the slot to the next, or the slot's copy a lap on shares under half a frame with the one before."""
    got = p.collected("slots_apart")
    if got and got.get("kind") is not None and got["kind"] != "mosaic_movie":
        return Result(0, limit, True, f"a {got['kind']}, not a mosaic movie")
    if not got or got.get("bad") is None:
        return Result(None, limit, False, "no slots kept for this pass")
    n = len(got["bad"])
    return Result(n, limit, n <= limit, f"{n} of {got['slots']} slots hold two places "
                  f"({got['steps']} steps inside a slot, {got['jumps']} jumps from lap to lap)",
                  where=", ".join(f"slot {s}" for s in got["bad"][:6]) or None, judged=got["slots"])


@slots_apart.collect
def _apart(ctx):
    """With the commit's own slots and laps, the measure itself worked out here (not the commit's)."""
    u, om = ctx.unit, ctx.om
    if u is None:
        return None
    if u.get("kind") != "mosaic_movie" or not u.get("z"):
        return {"kind": u.get("kind"), "bad": None}
    where, lap = om.slots(u), om.lap_of(u)
    F = om.FRAME
    prev, last, bad, steps, jumps = None, {}, set(), 0, 0
    for j, fr in enumerate(u["frames"]):
        x, y, z = fr[5:8]
        if where[j] is None or not z:
            continue
        c = (-x * z / u["z"] / F, -y * z / u["z"] / F)
        if prev is not None and prev[0] == where[j] and max(abs(c[0] - prev[1][0]), abs(c[1] - prev[1][1])) >= 0.25:
            bad.add(where[j])
            steps += 1
        key = (where[j], fr[2])
        if key in last and last[key][0] != lap[j]:
            q = last[key][1]
            if max(0.0, 1 - abs(c[0] - q[0])) * max(0.0, 1 - abs(c[1] - q[1])) < 0.5:
                bad.add(where[j])
                jumps += 1
        last[key], prev = (lap[j], c), (where[j], c)
    return {"kind": "mosaic_movie", "bad": sorted(bad), "slots": len({s for s in where if s is not None}),
            "steps": steps, "jumps": jumps}


@check("not_mosaic", kinds=("movie", "mosaic", "mosaic_movie"), default=False, owner="mosaic thread", worse_by=0.0,
       about="a pass that should build as a mosaic (or mosaic movie) built as a movie or a stare")
def not_mosaic(p, expect=("mosaic", "mosaic_movie"), limit=0):
    """1 when the commit built the item's pass as another kind than the item expects (meta pass_kind), else 0."""
    kind = (p.meta or {}).get("pass_kind")
    bad = int(kind not in tuple(expect))
    return Result(bad, limit, bad <= limit, f"built as {kind!r}, expected one of {list(expect)}")


ITEMS = [
    {"name": "npole0908-mosaicmovie", "kind": "pass", "frame": "W1883571253_1", "group": "hard",
     "watch": "a panel missing most of the time: the 2x2's columns are half a frame apart and were drawn as one slot",
     "checks": {"missing_panel": {}, "not_mosaic": {"expect": ["mosaic_movie"]}}, "rolling_views": [64, 116]},
    {"name": "npoledyn176-mosaicmovie", "kind": "pass", "frame": "W1733806054_1", "group": "hard",
     "watch": "2012 north pole 2x2 taken a column a lap (176SA NPOLEDYN001 W_1): four panels, not three with the top "
              "one jumping a frame left and right (Sam 12-10); no strips of earlier laps",
     "rolling_views": [32, 48, 64, 112]},
    {"name": "pearl151-mosaicmovie", "kind": "pass", "frame": "W1690929033_1", "group": "hard",
     "watch": "2011 storm 2x2 creeping a sixth of a frame a lap (151SA HRESPEARL001): four panels, not two",
     "rolling_views": [4, 8, 24]},
]
