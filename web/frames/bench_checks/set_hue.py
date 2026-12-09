"""
Colour-set hue streaks (Sam 2026-12-07, the 2010-12-06 Dione/Tethys transit: "they kind of turn yellow a little bit ...
weird artifacting that only is in movie mode"). A movie frame tinted by a colour set whose bodies the movie moved apart
between its filters (_per_body_planes, its report's per_body) took its hue pixel by pixel from channels that do not
line up: the misregistration came out as colour, pink and green streaks across Dione (141DI MUTUALEVE002 frames 30-31).

  set_hue_streaks   on those frames (per_body moves over MOVE px), the spread of hue over the lit body: one hue
                    measured on the set as Full color registers it gives a spread near 0; per-pixel misregistration
                    0.27 on Dione (Full color's own picture of that set: 0.07)
"""
import math

from bench_checks import Result, check

MOVE = 10.0     # canvas px: a set whose bodies the movie moved further than this between its filters is judged
SPREAD = 0.12   # the most a judged frame's hue may spread (95th less 5th percentile of ln R/G and ln B/G on the lit body)


def moves(rep):
    """The furthest a frame's report says the movie moved a body between its colour set's filters (per_body), px."""
    pb = (rep or {}).get("per_body") or {}
    return max((math.hypot(*d) for v in pb.values() if isinstance(v, list) for d in v if d), default=0.0)


def spread(rgba):
    """The spread of hue over a picture's lit pixels (their 20th to 95th brightness percentile, off the dark limb and
    white): the larger of the 5th-95th percentile ranges of ln R/G and ln B/G; None with under 200 such pixels."""
    import numpy as np
    a = rgba[..., :3].astype(np.float32) + 0.5
    lum = a.mean(axis=2)
    lit = (lum > 40) & ((rgba[..., 3] > 0) if rgba.shape[-1] == 4 else True)
    if lit.sum() < 200:
        return None
    lo, hi = np.percentile(lum[lit], [20, 95])
    m = lit & (lum >= lo) & (lum <= hi)
    if m.sum() < 200:
        return None
    rg, bg = np.log(a[..., 0] / a[..., 1])[m], np.log(a[..., 2] / a[..., 1])[m]
    return float(max(np.percentile(rg, 95) - np.percentile(rg, 5), np.percentile(bg, 95) - np.percentile(bg, 5)))


@check("set_hue_streaks", kinds=("movie",), default=False, owner="movie-look thread",
       about="a movie frame of a colour set whose bodies moved between its filters drawn in streaks of false colour")
def set_hue_streaks(p, limit=SPREAD, move=MOVE):
    """The largest hue spread over the item's tinted frames whose colour set's bodies the movie moved past move px."""
    vals = {}
    for f in p.frames():
        rep = p.reports.get(f) or {}
        if not rep.get("tint") or moves(rep) <= move:
            continue
        s = spread(p.load(f))
        if s is not None:
            vals[f] = round(s, 4)
    if not vals:
        return Result(0.0, limit, True, f"no tinted frame of a set whose bodies moved over {move:g} px", judged=0)
    where = max(vals, key=vals.get)
    worst = vals[where]
    n = sum(v > limit for v in vals.values())
    return Result(worst, limit, worst <= limit, f"hue spread on the lit body, worst {worst:.3f} at {where} "
                  f"({n} of {len(vals)} moved-set frames over {limit})", where=where,
                  values={k: v for k, v in vals.items() if v > limit}, judged=len(vals))


ITEMS = [
    {"name": "transit141-dione-movie", "kind": "pass", "frame": "N1670312859_1", "group": "hard",
     "watch": "Dione with Tethys passing, 2010-12-06: pink and green streaks and a yellow cast in movie mode only",
     "checks": {"set_hue_streaks": {}}},
    {"name": "wind138-saturn-movie", "kind": "pass", "frame": "N1663229817_1", "group": "hard",
     "watch": "Saturn wind movie, a false colour set (CB2, MT2, BL1) whose bodies move 134 px between filters: stays as main draws it",
     "checks": {"set_hue_streaks": {}}},
    {"name": "photom028-mimas-movie", "kind": "pass", "frame": "N1536636034_1", "group": "hard",
     "watch": "Mimas photometry pass, a false colour set (IR1, GRN, UV3) whose bodies move up to 225 px between filters: stays as main draws it",
     "checks": {"set_hue_streaks": {}}},
    {"name": "mutual158-titan-movie", "kind": "pass", "frame": "N1702247101_1", "group": "hard",
     "watch": "Titan mutual event whose colour sets move up to 75 px between filters", "checks": {"set_hue_streaks": {}}},
]
