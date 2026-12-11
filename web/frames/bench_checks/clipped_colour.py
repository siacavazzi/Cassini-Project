"""
Colour patches along a band's clipping (colour_patch): a colour mosaic or mosaic movie picture with a region of another
hue whose edge is a hue step with no step in brightness. Where the camera saturated one filter over part of a lit disk
(the VIMS ride-along Saturn maps' long WAC exposures saturate RED over 40-90% of it), a fill held at the white the
saturated tile is drawn at drew pink and salmon patches with ragged edges along RED's clipping (2014-09-14 NREGMOV001,
2012-11-27 NPOLMAP001), and a ratio read past a tile's edge drew a vivid green stripe (2012 north storm map,
176SA NORSTRM001). Sam 12-11: "why are the longest and best runs broken".
"""
from bench_checks import Result, check

STEP = 0.010    # hue (ln R/G or ln B/G) change a pixel, after a SIGMA px blur, that counts as an edge ...
SIGMA = 4.0     # ... at 1024 px on the picture's longest side (fine colour fringes along cloud bands blur away)
LUM_SHARE = 2   # ... where the brightness changes less than 1/LUM_SHARE of that (a hue step, not a feature's edge)
LONG = 0.08     # an edge counts when it runs this share of the lit picture's side or more (a patch, not a speck)


def patch_score(rgba):
    """(colour_patch) The long hue-only edges' pixels over the lit picture's side (sqrt of its lit area), and how many
    edges: 0 on a picture with none; the 2014 NREGMOV001 picture with its pink patch 11, NORSTRM001's green stripe 53."""
    import cv2
    import numpy as np
    a = np.asarray(rgba)[..., :3].astype(np.float32)
    s = 1024 / max(a.shape[:2])
    if s != 1:
        a = cv2.resize(a, (round(a.shape[1] * s), round(a.shape[0] * s)), interpolation=cv2.INTER_AREA)
    rgb = a + 1.0
    lum = rgb.mean(axis=2)
    lit = (lum > 0.25 * np.percentile(lum, 99)) & (a.min(axis=2) < 250)   # (lit, not white)
    lit = cv2.erode(lit.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)   # (off the limb and the edges)
    side = float(np.sqrt(lit.sum()))
    if side < 50:
        return None, 0
    blur = lambda x: cv2.GaussianBlur(x, (0, 0), SIGMA)
    grad = lambda x: np.hypot(cv2.Sobel(x, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(x, cv2.CV_32F, 0, 1, ksize=3)) / 8
    hue = np.maximum(grad(blur(np.log(rgb[..., 0] / rgb[..., 1]))), grad(blur(np.log(rgb[..., 2] / rgb[..., 1]))))
    edge = lit & (hue > STEP) & (hue > LUM_SHARE * grad(blur(np.log(lum))))
    n, _, st, _ = cv2.connectedComponentsWithStats(edge.astype(np.uint8), connectivity=8)
    keep = [i for i in range(1, n) if max(st[i, 2], st[i, 3]) >= LONG * side]
    return float(sum(st[i, 4] for i in keep)) / side, len(keep)


@check("colour_patch", kinds=("mosaic", "mosaic_movie"), default=False, owner="mosaic colour panels",
       about="pink, salmon or green patches with ragged edges in a colour mosaic movie (a filter the camera saturated)")
def colour_patch(p, limit=5.0):
    """The worst of the item's mosaic pictures (the finished mosaic, the rolling pictures): the long hue-only edges'
    pixels over the lit picture's side (patch_score), held to limit. Clean Saturn mosaics score 0-4 (cloud bands'
    colour fringes); a filter's saturated patch held white 10-120."""
    pics = [f for f in p.names() if f.endswith(".webp") and (f.startswith("rolling") or f == "mosaic.webp")]
    if not pics:
        return Result(None, limit, True, "no mosaic picture")
    vals = {}
    for f in pics:
        v, _ = patch_score(p.load(f))
        if v is not None:
            vals[f] = round(v, 2)
    if not vals:
        return Result(None, limit, True, "nothing lit")
    worst = max(vals, key=vals.get)
    return Result(vals[worst], limit, vals[worst] <= limit,
                  f"hue-only edges {vals[worst]:.1f} px per side of the lit picture on {worst} ({len(vals)} pictures)",
                  where=worst, values=vals, judged=len(vals))


ITEMS = [
    {"name": "nregmov208-mosaicmovie", "kind": "pass", "frame": "W1789410840_1", "group": "hard",
     "watch": "2014-09-14 Saturn 2-panel movie (208SA NREGMOV001): no pink patch where RED saturated over the disk",
     "checks": {"colour_patch": {}}, "rolling_views": [325]},
    {"name": "norstrm176-mosaicmovie", "kind": "pass", "frame": "W1733873492_1", "group": "hard",
     "watch": "2012 north storm map (176SA NORSTRM001): no vivid green stripe down a panel",
     "checks": {"colour_patch": {}}, "rolling_views": [157]},
    {"name": "regmap178-mosaicmovie", "kind": "pass", "frame": "W1736233243_1", "group": "hard",
     "watch": "2013 Saturn map (178SA REGMAP001, RED saturated over 80% of every frame): pale gold, no green blotches",
     "checks": {"colour_patch": {}}, "rolling_views": [101]},
]
