"""
Tint off the target (Sam 2026-12-11, hype reel: "the best runs can't stay broken"). A movie frame tinted with one hue
for its colour set (the set's bodies moved apart between its filters: set_hue, its report's set_hue) took that hue from
the target's disk alone and drew the whole picture in it. Where another body fills the frame past the target, it came
out in the target's colour: Titan grey behind a 40 px Enceladus in 162EN MUTUALEVE001 (2012-03-12), Saturn grey
behind the moons of its mutual events, Saturn orange behind Titan.

  tint_off_body   on one-hue frames whose set, as Full color registers it (collected with the commit's own
                  color_image.load_aligned), shows more lit pixels off the target's disk than on it, in a hue apart
                  from the disk's (HUE_GAP): how far the drawn frame's lit pixels' median hue (ln R/G, ln B/G) is from
                  the off-disk hue. Full color's off-disk hue is the truth here; the disk's own hue drawn over it is
                  the defect.
"""
import math

from bench_checks import Result, check

HUE_GAP = 0.06   # ln units: a set whose off-disk hue is this far from its disk's (either channel) is judged
LIMIT = 0.05     # ln units: the most the drawn frame's median hue may stray from the off-disk hue
OFF = 1.1        # of the target's radius: off the disk past this (obs_mosaic.SET_HUE_OFF)
DISK = 0.9       # of the target's radius: on the disk within this (obs_mosaic.SET_HUE_DISK)
LIT = 0.25       # of the set's bright end (obs_mosaic.SET_HUE_LIT)


def _logs(h):
    return (math.log(h[0] / h[1]), math.log(h[2] / h[1]))


def _hues(ctx, ids):
    """(disk hue, off-disk hue, disk lit px, off-disk lit px) of a colour set as Full color registers it."""
    import numpy as np
    import color_image
    u = ctx.unit
    path = {fr[1]: fr[0] for fr in u["frames"]}
    imgs, valid, lbl, report = color_image.load_aligned([path[i] for i in ids])
    if len(imgs) != 3 or report.get("per_body_failed"):
        return None
    disp = np.stack([(im[..., 0] if im.ndim == 3 else im).astype(np.float32) / 255 for im in imgs], -1)
    y = disp.mean(axis=2)
    ok = np.asarray(valid, bool) & (disp.min(axis=2) > 0)
    disk = color_image._still_disk(lbl, disp.shape[:2]) if lbl is not None else None
    if disk is None or not ok.any():
        return None
    yy, xx = np.ogrid[:disp.shape[0], :disp.shape[1]]
    d2 = (xx - disk[0]) ** 2 + (yy - disk[1]) ** 2
    lit = ok & (y > LIT * float(np.percentile(y[ok], 99)))
    on, off = lit & (d2 <= (DISK * disk[2]) ** 2), lit & (d2 > (OFF * disk[2]) ** 2)
    med = lambda m: [round(float(v), 4) for v in np.median(disp[m] / y[m][:, None], axis=0)] if m.sum() >= 100 else None
    return {"on": med(on), "off": med(off), "on_px": int(on.sum()), "off_px": int(off.sum())}


@check("tint_off_body", kinds=("movie",), default=False, owner="tint body thread",
       about="a movie frame of a colour set drawn all in the target's hue where another body fills the frame")
def tint_off_body(p, limit=LIMIT, gap=HUE_GAP):
    import numpy as np
    sets = (p.collected("tint_off_body") or {}).get("sets")
    if sets is None:
        return Result(None, limit, True, "the build kept no set hues (collect hook missing)")
    vals = {}
    for f in p.frames():
        rep = p.report(f)
        if not rep.get("set_hue") or rep.get("set_hue") == "grey" or not rep.get("ids"):
            continue
        got = sets.get(",".join(rep["ids"]))
        if not got or not got.get("off") or got["off_px"] <= got["on_px"]:
            continue
        if got.get("on") and max(abs(a - b) for a, b in zip(_logs(got["on"]), _logs(got["off"]))) < gap:
            continue
        a = p.load(f)[..., :3].astype(np.float32) + 0.5
        lum = a.mean(axis=2)
        lit = lum > 40
        if lit.sum() < 200:
            continue
        drawn = (float(np.median(np.log(a[..., 0] / a[..., 1])[lit])), float(np.median(np.log(a[..., 2] / a[..., 1])[lit])))
        want = _logs(got["off"])
        vals[f] = round(max(abs(drawn[0] - want[0]), abs(drawn[1] - want[1])), 4)
    if not vals:
        return Result(0.0, limit, True, "no one-hue frame whose set shows another body past the target", judged=0)
    where = max(vals, key=vals.get)
    n = sum(v > limit for v in vals.values())
    return Result(vals[where], limit, vals[where] <= limit,
                  f"drawn hue off the set's off-disk hue, worst {vals[where]:.3f} at {where} ({n} of {len(vals)} over {limit})",
                  where=where, values={k: v for k, v in vals.items() if v > limit}, judged=len(vals))


@tint_off_body.collect
def _sets(ctx):
    u = ctx.unit
    if u is None:
        return {"sets": None}
    colour = ctx.om._filters(u)[3]
    out = {}
    for run in ctx.om.colour_sets(u["frames"]):
        ids = [u["frames"][j][1] for f, j in run if colour and f in colour]
        if len(ids) != 3:
            continue
        ids = [i for f in colour for i in ids if u["frames"][[fr[1] for fr in u["frames"]].index(i)][2] == f]
        try:
            got = _hues(ctx, ids)
        except Exception:   # noqa: BLE001  (a set that does not register: not judged)
            got = None
        if got:
            out[",".join(ids)] = got
    return {"sets": out}


ITEMS = [
    {"name": "mutual162-titan-enceladus-movie", "kind": "pass", "frame": "N1710205015_1", "group": "hard",
     "watch": "2012-03-12 Enceladus in front of Titan (162EN MUTUALEVE001): Titan fills the frame in its own orange, "
              "not Enceladus' grey (Sam 12-11, set_hues off the disk)", "checks": {"tint_off_body": {}}},
    {"name": "mutual128-dione-titan-movie", "kind": "pass", "frame": "N1647091889_1", "group": "hard",
     "watch": "2012 Dione in front of Titan (128DI MUTUALEVE001): Titan in its own colour behind a grey Dione",
     "checks": {"tint_off_body": {}}},
    {"name": "mutual128-rhea-saturn-movie", "kind": "pass", "frame": "N1648104277_1", "group": "hard",
     "watch": "2012 Rhea over Saturn (128RH MUTUALEVE003): Saturn in its own colour, Rhea in its own",
     "checks": {"tint_off_body": {}}},
    {"name": "mutual148-titan-saturn-movie", "kind": "pass", "frame": "N1684686307_1", "group": "hard",
     "watch": "2011 Titan over Saturn (148TI MUTUALEVE003): Titan orange, Saturn not painted Titan's orange",
     "checks": {"tint_off_body": {}}},
]
