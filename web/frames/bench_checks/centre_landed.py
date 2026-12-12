"""
Centred body landed check (2026-12-12, after PR 728: 3,417 UNK/SKY frames centred "by SPICE" at the negative of SPICE's
shift, their body pushed away from the middle by twice its offset, 1,201 centred pictures live). No check looked at
where a centred picture's body ends up, so a wrong sign, scale, camera correction or turn anywhere between the
geometry and the canvas ships with every report saying "centred". shown_place (728) checks the seen rule's geometry;
this checks the pictures themselves, whatever moved them.

  centre_landed   on each picture reported centred whose body fits on it, the share of its lit pixels lying outside
                  the body's disk drawn about the canvas middle (SPICE's radius, RING_REACH times it for Saturn's rings, HAZE_REACH for Titan's haze,
                  plus LANDED_MARGIN and the movie's own stabilizing shift). The worst picture's share. Limit 0.1.

A crescent, a half-lit disk or a limb lies inside its disk wherever the sun is, so phase plays no part; a body moved
off the middle by more than a few px puts much of its light outside. Pictures whose body is a speck (under SPECK px
across) or too big to fit, or with nothing lit, are not judged.
"""
from bench_checks import Result, check, lit_mask

LANDED_MARGIN = 8.0     # px on the picture: the pointing's own frame to frame error and the limb's blur
LANDED_SLACK = 0.1      # of the radius: a haze or atmosphere over the limb (Titan's)
RING_REACH = 2.35       # Saturn's disk radius to the A ring's outer edge
HAZE_REACH = {"TITAN": 1.25}   # a body's haze lit past its solid limb: Titan's detached haze layers reach ~500 km
                               # over 2,575 km (titan04-composite, 00BTI: its lit haze ring 1.1 to 1.2 radii out)
SPECK = 6.0             # px across: smaller is a speck, judged by nothing here
LIT_PIECE = 0.005       # of the lit area: smaller lit pieces (stars, cosmic rays, another moon's speck) are left out


def outside_share(rgba, radius, shift=(0.0, 0.0), centre=None):
    """The share of the picture's lit pixels (its large lit pieces) outside the circle of radius about its middle
    (moved by shift), or None with nothing lit."""
    import cv2
    import numpy as np
    lit = lit_mask(rgba)
    if not lit.any():
        return None
    n, labels, stats, _ = cv2.connectedComponentsWithStats(lit.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= LIT_PIECE * lit.sum()
    lit = keep[labels]
    if not lit.any():
        return None
    h, w = lit.shape
    cx, cy = centre if centre is not None else ((w - 1) / 2, (h - 1) / 2)
    ys, xs = np.nonzero(lit)
    d = np.hypot(xs - cx - shift[0], ys - cy - shift[1])
    return float((d > radius).mean())


@check("centre_landed", kinds=("still", "composite", "movie"), default=True, owner="silent-failure audit",
       worse_by=0.0, about="a picture reported centred on its body with the body away from the middle (a wrong "
                            "sign or scale in the shift: 728's seen frames pushed off by twice their offset)")
def centre_landed(p, limit=0.1):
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
        reach = r * (RING_REACH if body == "SATURN" else HAZE_REACH.get(body, 1.0)) * k
        if 2 * r * k < SPECK or reach > min(h, w) / 2:
            continue
        shift = (rep.get("stabilized") or {}).get("shift") or [0.0, 0.0]
        centre = (-view[0] * k - 0.5, -view[1] * k - 0.5)
        share = outside_share(rgba, reach * (1 + LANDED_SLACK) + LANDED_MARGIN + k * float(abs(complex(*shift))),
                              centre=centre)
        if share is None:
            continue
        judged += 1
        values[name] = round(share, 3)
        if share > worst:
            worst, where = share, name
    if not judged:
        return Result(None, limit, True, "no centred picture with a body that fits to judge")
    return Result(worst, limit, worst <= limit,
                  f"worst {worst:.0%} of a centred body's light outside its disk about the middle ({judged} pictures)",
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
