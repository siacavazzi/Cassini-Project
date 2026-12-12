"""
Centred body landed check (2026-12-12, after PR 728: 3,417 UNK/SKY frames centred "by SPICE" at the negative of SPICE's
shift, their body pushed away from the middle by twice its offset, 1,201 centred pictures live). No check looked at
where a centred picture's body ends up, so a wrong sign, scale, camera correction or turn anywhere between the
geometry and the canvas ships with every report saying "centred". shown_place (728) checks the seen rule's geometry;
this checks the pictures themselves, whatever moved them.

  centre_landed   on each picture reported centred whose body fits on it, how little of the body's disk drawn about
                  the canvas middle (SPICE's radius, moved by the movie's own stabilizing shift) has light in it: 1 - its
                  lit share / LANDED_LIT, at least 0. The worst picture's. Limit 0.6 (under 1.2 % lit).

A centred body fills its disk about the middle with at least a crescent's light, wherever the sun is; a body moved off
by more than its radius leaves that disk to the sky. Light elsewhere in the picture (Saturn behind a moon, the rings
beside Pan, a plume) plays no part, so a busy scene raises no false alarm (judging the light outside the disk instead
failed 21 of 43 items on main, nearly all for rings and Saturn behind the body). What it cannot see: a body pushed off
onto another lit body. Pictures whose body is a speck (under SPECK px across) or too big to fit are not judged.
"""
from bench_checks import Result, check, lit_mask

LANDED_LIT = 0.03       # the share of a centred body's disk that is lit at the least (a thin crescent: 128 px Titan
                        # sunlit 2 px deep is 3 %; titan04-composite's
                        # haze-lit Titan is 2 %)
BODY_SEEN = 0.08        # of the disk's area: the least one lit piece must cover for the body to count as seen
                        # (an eclipsed Io's volcano glow is ~3 %; a thinner crescent is left unjudged)
SPECK = 20.0            # px across on the picture: smaller is a speck (a small moon's irregular shape and the pointing's
                        # few px put it beside a circle of its mean radius), judged by nothing here


def lit_share(rgba, radius, centre):
    """The share of the circle of radius about centre (picture px) that is lit (bench_checks.lit_mask), or None when
    no lit piece of the picture is BODY_SEEN of that disk: a body in eclipse or night side, nowhere to be
    seen, so where it landed cannot be told (m-io00-pass: Io in Jupiter's shadow, only stars and a volcano's
    hot spot lit)."""
    import numpy as np
    from scipy import ndimage
    lit = lit_mask(rgba)
    pieces, n = ndimage.label(lit)
    biggest = np.bincount(pieces.ravel())[1:].max() if n else 0
    if biggest < BODY_SEEN * np.pi * radius * radius:      # (stars, cosmic rays and hot spots are small pieces)
        return None
    h, w = lit.shape
    yy, xx = np.mgrid[:h, :w]
    inside = np.hypot(xx - centre[0], yy - centre[1]) <= radius
    return float(lit[inside].mean()) if inside.any() else None


@check("centre_landed", kinds=("still", "composite", "movie"), default=True, owner="silent-failure audit",
       worse_by=0.0, about="a picture reported centred on its body with nothing lit where the body should be (a wrong "
                            "sign or scale in the shift: 728's seen frames pushed off by twice their offset)")
def centre_landed(p, limit=0.6):
    got = p.collected("centre_landed")
    if not got or got.get("error"):
        return Result(None, limit, True, f"the build kept no disk sizes ({(got or {}).get('error', 'collect hook missing')})")
    disks = got.get("disks") or {}
    names = p.frames() or [n for n in (p.main(),) if n]
    worst, where, judged, values = 0.0, None, 0, {}
    for name in names:
        rep = p.report(name)
        if rep.get("centred") is not True:
            continue
        fid = rep.get("id") or (rep.get("ids") or [None])[0]
        disk = disks.get(fid)
        if not disk:
            continue
        body, r = disk
        rgba = p.load(name)
        h, w = rgba.shape[:2]
        view = rep.get("view") or [-512.0, -512.0, 1024.0, 1024.0]
        k = w / float(view[2])                         # picture px per full resolution frame px
        if 2 * r * k < SPECK or r * k > min(h, w) / 2:
            continue
        shift = (rep.get("stabilized") or {}).get("shift") or [0.0, 0.0]
        mid = (-view[0] * k - 0.5, -view[1] * k - 0.5)
        # (at the middle and moved by the movie's steadying shift, either way: the better of them)
        tries = [lit_share(rgba, r * k, (mid[0] + sx * shift[0] * k, mid[1] + sx * shift[1] * k))
                 for sx in ((0, 1, -1) if any(shift) else (0,))]
        tries = [t for t in tries if t is not None]
        if not tries:
            continue
        got = max(tries)
        share = max(0.0, 1.0 - got / LANDED_LIT)
        judged += 1
        values[name] = round(share, 3)
        if share > worst:
            worst, where = share, name
    if not judged:
        return Result(None, limit, True, "no centred picture with a body that fits to judge")
    return Result(worst, limit, worst <= limit,
                  f"worst: {(1 - worst) * LANDED_LIT:.1%} of the centred body's disk about the middle lit ({judged} pictures)",
                  where=where, values=values, judged=judged)


@centre_landed.collect
def _disks(ctx):
    """{frame: [body, radius px]}: SPICE's disk radius for the body each of the item's frames is centred on, on the
    full resolution frame (color_image._still_disk, the body the label names after the seen rule)."""
    import color_image
    import label_handler
    it, u = ctx.item, ctx.unit
    if u:
        frames = [(fr[1], fr[0]) for fr in u["frames"]]
    else:
        ids = list(it.get("set") or [it.get("frame")])
        frames = [(f, f"{ctx.fs.FOLDERS[f[0]]}/{f}.png") for f in ids if f]
    out = {}
    for fid, path in frames:
        try:
            lbl = label_handler.label(path, as_png=True)
            disk = color_image._still_disk(lbl, (1024, 1024))
        except Exception:   # noqa: BLE001  (no disk: the frame is not judged)
            disk = None
        if disk:
            out[fid] = [str(lbl.info.get("TARGET_NAME", "")).strip('" '), round(float(disk[2]), 2)]
    return {"disks": out}


ITEMS = [
    {"name": "titan-shown-landed", "kind": "still", "frame": "N1481149251_3", "group": "hard",
     "watch": "Titan in an optical-navigation frame filed under SKY (2004-12): centred on the middle, not pushed off",
     "checks": {"centre_landed": {}}},
]
