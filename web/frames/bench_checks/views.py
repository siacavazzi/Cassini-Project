"""
View and colour-set checks (Sam 2026-12-01, the 2013 hexagon movies on the staging site):

  view_hops        a movie whose camera goes back and forth between two or more views plays every frame as it was
                   taken, so the picture jumps from view to view every few frames (199SA NREGMAP001's WAC between
                   two views of the north pole, 191SA FEATRAK001's WAC beside the NAC's feature track). Such a pass
                   is a mosaic movie: each view a panel refreshed in place (obs_mosaic._alternates). A movie centred
                   on its body holds the body still whichever view a frame is at, and does not jump
  sets_played_grey a movie that takes its colour sets lap after lap (two or more sets of two or more colour filters)
                   but plays every frame grey (199TI CLOUD001's second pass: MT1, CB3 x3 with CB1, CB2, MT2, then
                   with RED, GRN, BL1; neither colour set came round twice, and its CB3 and MT1 pair, in both
                   sets, was only looked for in sets of two)

Both read what the build kept of the pass (their collect hooks: its frames' places and its colour sets, worked out
here from the frames alone, so every commit is judged alike) with the movie's own frame reports (centred, color).
"""
import collections

from bench_checks import Result, check

APART = 0.3    # of a frame: a frame this far from where the camera last took each view is at a view of its own
LEAST = 3      # frames a view needs to count
BACK = 0.5     # share of moves between views that come back to a view taken before ...
RETURNS = 2    # ... and how many such returns, for a pass that goes back and forth
PLAIN = ("CL1/CL2", "CL1", "CL2")


def views_of(places, apart=APART):
    """The view of each place [(x, y) in frames, or None]: nearest view's latest place within apart, else a new view."""
    last, out = [], []
    for p in places:
        if p is None:
            out.append(None)
            continue
        d = [max(abs(p[0] - q[0]), abs(p[1] - q[1])) for q in last]
        k = min(range(len(d)), key=d.__getitem__) if d and min(d) < apart else None
        if k is None:
            last.append(p)
            k = len(last) - 1
        else:
            last[k] = p
        out.append(k)
    return out


def returns(places):
    """(views of LEAST frames or more, times the camera comes back to a view it left, moves between those views)."""
    at = [k for k in views_of(places) if k is not None]
    count = collections.Counter(at)
    big = {k for k, c in count.items() if c >= LEAST}
    runs = []
    for k in at:
        if k in big and (not runs or runs[-1] != k):
            runs.append(k)
    return len(big), len(runs) - len(set(runs)), max(len(runs) - 1, 0)


@check("view_hops", kinds=("movie", "mosaic_movie"), default=True, owner="alternating views thread", worse_by=0.0,
       about="a movie jumps back and forth between two or more views (a pass that should play as a mosaic movie)")
def view_hops(p, limit=RETURNS - 1):
    got = p.collected("view_hops")
    if not got or got.get("places") is None:
        return Result(None, limit, True, "the build kept no places (collect hook missing)")
    if got.get("kind") != "movie":
        return Result(0, limit, True, f"plays as a {got.get('kind')}: each view a panel of its own")
    frames = p.frames()
    if frames and all(p.report(f).get("centred") for f in frames):
        return Result(0, limit, True, f"centred on its body in all {len(frames)} frames: the views do not jump")
    views, back, moves = returns([tuple(x) if x else None for x in got["places"]])
    hops = back if views >= 2 and back >= RETURNS and back >= BACK * moves else 0
    return Result(hops, limit, hops <= limit,
                  f"{views} views of {LEAST}+ frames; the camera comes back to a view it left {back} times in {moves} "
                  f"moves between them", judged=len(got["places"]))


@view_hops.collect
def _places(ctx):
    u = ctx.unit
    if u is None:
        return {"places": None}
    z = u.get("z")
    places = [None if not (fz and z) else (-x * fz / z / ctx.om.FRAME, -y * fz / z / ctx.om.FRAME)
              for *_, x, y, fz in u["frames"]]
    return {"kind": u.get("kind"), "places": places}


@check("sets_played_grey", kinds=("movie",), default=True, owner="alternating views thread", worse_by=0.0,
       about="a movie that takes colour sets lap after lap plays every frame black and white")
def sets_played_grey(p, limit=0):
    got = p.collected("sets_played_grey")
    if not got or got.get("sets") is None:
        return Result(None, limit, True, "the build kept no colour sets (collect hook missing)")
    frames = p.frames()
    coloured = sum(1 for f in frames if p.report(f).get("color"))
    n = got["sets"]
    grey = n if n >= 2 and frames and not coloured else 0
    return Result(grey, limit, grey <= limit,
                  f"{n} colour sets of 2+ colour filters; {coloured} of {len(frames)} frames shown in colour",
                  judged=len(frames))


@sets_played_grey.collect
def _sets(ctx):
    u = ctx.unit
    if u is None or not hasattr(ctx.om, "colour_sets"):
        return {"sets": None}
    n = 0
    for run in ctx.om.colour_sets(u["frames"]):
        colours = {f for f, _ in run if f not in PLAIN and not ctx.om._polarizer(f)}
        n += len(colours) >= 2
    return {"sets": n}


ITEMS = [
    {"name": "hexagon199-movie", "kind": "pass", "frame": "W1764314558_1", "group": "hard",
     "watch": "2013 north pole map (199SA NREGMAP001 WAC): two views each lap, panels refreshed in place, no jumping "
              "back and forth (Sam 2026-12-01)"},
    {"name": "featrak191w-movie", "kind": "pass", "frame": "W1749054357_1", "group": "hard",
     "watch": "2013 WAC beside the NAC's hexagon feature track (191SA FEATRAK001): views as panels, no hopping"},
    {"name": "titancloud199-movie", "kind": "pass", "frame": "N1764402689_1", "group": "hard",
     "watch": "Titan cloud watch 199TI CLOUD001's second pass: its two visits' colour sets in colour (CB3/MT1 pair), "
              "not 14 grey frames (Sam 2026-12-01)"},
]
