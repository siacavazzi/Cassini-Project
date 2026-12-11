"""
Colour-set check (Sam 2026-12-01, the 2013 Titan cloud watch on the staging site):

  sets_played_grey a movie that takes its colour sets lap after lap (two or more sets of two or more colour filters)
                   but plays every frame grey (199TI CLOUD001's second pass: MT1, CB3 x3 with CB1, CB2, MT2, then
                   with RED, GRN, BL1; neither colour set came round twice, and its CB3 and MT1 pair, in both
                   sets, was only looked for in sets of two)

It reads the pass's colour sets (its collect hook, from the frames alone with the commit's colour_sets) and the
movie's own frame reports (color).
"""
from bench_checks import Result, check

PLAIN = ("CL1/CL2", "CL1", "CL2")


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
    {"name": "titancloud199-movie", "kind": "pass", "frame": "N1764402689_1", "group": "hard",
     "watch": "Titan cloud watch 199TI CLOUD001's second pass: its two visits' colour sets in colour (CB3/MT1 pair), "
              "not 14 grey frames (Sam 2026-12-01)"},
]
