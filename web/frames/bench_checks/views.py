"""
View check (Sam 2026-12-01, the 2013 hexagon movies on the staging site):

  view_hops        a movie whose camera goes back and forth between two or more views plays every frame as it was
                   taken, so the picture jumps from view to view every few frames (199SA NREGMAP001's WAC between
                   two views of the north pole). Such a movie plays its main view, the frames at its other views
                   showing the picture before them (obs_mosaic._aside_views); a movie centred on its body holds the
                   body still whichever view a frame is at, and does not jump

It reads what the build kept of the pass (its collect hook: its frames' places, worked out here from the frames
alone, so every commit is judged alike) with the movie's own frame reports (centred).
"""
import collections

from bench_checks import Result, check

APART = 0.3    # of a frame: a frame this far from where the camera last took each view is at a view of its own
LEAST = 3      # frames a view needs to count
BACK = 0.5     # share of moves between views that come back to a view taken before ...
RETURNS = 2    # ... and how many such returns, for a pass that goes back and forth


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
    # (a frame at another view of a movie playing its main view shows the picture before it: no hop, left out)
    aside = set(got.get("aside") or ())
    views, back, moves = returns([tuple(x) if x and j not in aside else None for j, x in enumerate(got["places"])])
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
    return {"kind": u.get("kind"), "places": places, "aside": sorted(u.get("aside_view") or ())}


ITEMS = [
    {"name": "hexagon199-movie", "kind": "pass", "frame": "W1764314558_1", "group": "hard",
     "watch": "2013 north pole map (199SA NREGMAP001 WAC): plays the hexagon view, the other view's frame each lap "
              "stepped over, no jumping back and forth, no repeated picture (Sam 2026-12-01)"},
    {"name": "featrak191w-movie", "kind": "pass", "frame": "W1749054357_1", "group": "hard",
     "watch": "2013 WAC beside the NAC's hexagon feature track (191SA FEATRAK001): known hops (views of equal share, "
              "per-view movies a follow-up); must not get worse"},
]
