"""
Movie frames drawn far darker than their pass's sky (Sam 12-01: 196SA COMPSIT003's rings crushed to black in Full while
Color kept them; "a lot of movies look darker").

  full_own_black   the worst ratio of a movie tile's own black (tile_scale's black_of: the frame's own sky, raised
                   for stray light or an 8-bit sky's whole codes) to its pass's sky black at that time (sky_track),
                   counting a tile only where the rise is also over OWN_RISE_WHITE of the pass's white. A frame's own
                   black three or more times its sky's takes faint real light under black (rings, haze) that
                   Processed and Color show. A frame lit all over by stray light can need its own black: it shows as
                   known on main, and a candidate that raises it further fails.
"""
from bench_checks import Result, check

OWN_RISE_WHITE = 0.01   # a tile's own black counts when it is this share of the pass's white over its sky's black


@check("full_own_black", kinds=("movie",), default=True, owner="movie thread", worse_by=0.25,
       about="a movie frame drawn darker than its own sky: faint rings or haze crushed to black in Full")
def full_own_black(p, limit=3.0):
    got = p.collected("full_own_black")
    if not got or got.get("tiles") is None:
        return Result(None, limit, True, "the build kept no tile blacks (collect hook missing)")
    rows = got["tiles"]
    if not rows:
        return Result(0.0, limit, True, "no tile drew a black of its own")
    worst = max(rows, key=lambda r: r[1])
    over = [r for r in rows if r[1] > limit]
    return Result(round(worst[1], 2), limit, worst[1] <= limit,
                  f"worst tile black {worst[1]:.1f}x its sky's (tile {worst[0]}); {len(over)} of {got.get('of')} tiles "
                  f"over {limit}x", where=f"tile {worst[0]}",
                  values={str(r[0]): round(r[1], 2) for r in over})


@full_own_black.collect
def _blacks(ctx):
    """Each movie tile's own black and its sky track's black at the frame's time, from the commit's tile reports."""
    u, om = ctx.unit, ctx.om
    if u is None or u.get("mosaic") or u.get("kind") == "mosaic_movie" or not u.get("movie"):
        return None
    scale = om.plan(u, ctx.cache)["display_scale"]
    white = float(scale.get("white") or 0.0)
    rows = []
    for j in range(len(u["frames"])):
        t = om.tile(u, j, ctx.cache, scale)
        own, track = t.get("black"), t.get("track_black")
        if own is None or not track or track <= 0:
            continue
        if own - track > OWN_RISE_WHITE * white:
            rows.append([j, own / track])
        else:
            rows.append([j, 1.0])
    return {"tiles": [r for r in rows if r[1] > 1.0], "of": len(u["frames"])}
