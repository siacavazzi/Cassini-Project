"""
True colour balance check (approach movies thread, 2026-12-11):

  green_as_red  a true colour set of a giant planet drawn with its green as bright as its red: the lime-cream cast the
                narrow-angle camera's CB1 / GRN / BL1 sets of Jupiter (2000) and Saturn (2004) had while CB1 was not
                taken as RED in natural color (calibration.RED_STANDINS) and the set was balanced as false color

Jupiter and Saturn are redder than green in every natural colour set of the mission (their eye colours, 255,237,206
and the like): on the lit disk, linear red over green is 1.08 to 1.26 in the natural balance, and 1.01 in the false
balance's lime cast. The check reads the composite alone.
"""
from bench_checks import Result, check, lit_mask


@check("green_as_red", kinds=("composite", "still"), default=False, owner="approach movies thread",
       about="a true colour picture of Jupiter or Saturn drawn lime-cream: green as bright as red on the lit disk")
def green_as_red(p, limit=0.96):
    """Linear green over red on the lit disk (the lit pixels from its 30th to 95th brightness percentile, away from the
    dark limb and terminator), held to limit: the false balance's lime cast scores about 0.99, natural color 0.80-0.93."""
    import numpy as np
    f = p.main()
    a = p.load(f)
    m = lit_mask(a, 0.2)
    if m.sum() < 200:
        return Result(None, limit, True, "body too small to judge")
    lum = a[..., :3].astype(np.float32).mean(axis=2)
    lo, hi = np.percentile(lum[m], [30, 95])
    use = m & (lum >= lo) & (lum <= hi)
    lin = ((a[..., :3][use].astype(np.float64) / 255.0) ** 2.2).mean(axis=0)
    r, g, b = (float(v) for v in lin)
    val = g / max(r, 1e-9)
    return Result(val, limit, val <= limit,
                  f"lit disk linear R:G:B {r / g:.3f}:1:{b / g:.3f} (green over red {val:.3f})", where=f,
                  judged=int(use.sum()))
