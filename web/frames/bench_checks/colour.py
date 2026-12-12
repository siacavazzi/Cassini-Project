"""
Colour checks: a colour picture or sequence drawn gray (gray_colour: Titan cloud watches in black and white, June
2004 Saturn with no colour, colour sets dropped to gray because a channel did not line up), and a colour cast on a
body that should be near neutral (body_tint: orange icy moons).
"""
from bench_checks import Result, chroma, check, lit_mask
from bench_checks.movies import played

GRAY = 0.01       # chroma under this: the picture is gray (a colour picture of Saturn or a moon sits at 0.02-0.6)


def _pictures(p, every=1):
    """The pictures that show the item: a movie's played frames, else its main picture(s)."""
    if "movie" in p.kinds:
        shown, _ = played(p)
        return shown[::every]
    names = [f for f in ("composite.webp", "mosaic.webp", "rolling.webp", "still.webp") if f in p.names()]
    return names[:1]


@check("gray_colour", kinds=("composite", "movie", "mosaic", "mosaic_movie"), default=("composite",),
       about="a picture or sequence that should be in colour is drawn gray (black and white)")
def gray_colour(p, max_gray=0.0, expect="colour"):
    """The share of the item's shown pictures that are gray (chroma under GRAY), held to max_gray. Composites run it
    by default (a colour composite drawn gray is the defect); a pass names it when it should play in colour."""
    pics = _pictures(p)
    if not pics:
        return Result(None, max_gray, True, "no picture")
    vals = {}
    for f in pics:
        c = chroma(p.load(f))
        vals[f] = None if c is None else round(c, 4)
    judged = [v for v in vals.values() if v is not None]
    if not judged:
        return Result(None, max_gray, True, "nothing lit")
    gray = sum(v < GRAY for v in judged) / len(judged)
    why = {p.report(f).get("grey") for f in pics if p.report(f).get("grey")}
    return Result(gray, max_gray, gray <= max_gray,
                  f"{gray:.0%} of {len(judged)} pictures gray (median chroma {sorted(judged)[len(judged) // 2]:.3f})"
                  + (f"; the pipeline says: {', '.join(sorted(map(str, why)))}" if why else ""),
                  where=next((f for f, v in vals.items() if v is not None and v < GRAY), None))


@check("body_tint", kinds=("still", "composite", "movie", "mosaic"), default=False,
       about="a colour cast on a body that should be near neutral (orange icy moons)")
def body_tint(p, limit=0.06, rgb=(1.0, 1.0, 1.0)):
    """On the body's lit disk (the lit pixels from its 30th to its 95th brightness percentile, away from the dark limb
    and terminator and from white): the largest |ln| of red over green and blue over green, against the expected
    ratios rgb. Enceladus drawn [1.12, 1.01, 0.77] (the orange cast, #570) scores 0.27; near gray scores under 0.05."""
    import numpy as np
    f = p.main()
    a = p.load(f)
    m = lit_mask(a, 0.2)
    if m.sum() < 200:
        return Result(None, limit, True, "body too small to judge")
    lum = a[..., :3].astype(np.float32).mean(axis=2)
    lo, hi = np.percentile(lum[m], [30, 95])
    use = m & (lum >= lo) & (lum <= hi) & (a[..., :3].max(axis=2) < 250)
    if use.sum() < 100:
        return Result(None, limit, True, "no unclipped disk to judge")
    r, g, b = (float(a[..., k][use].astype(np.float64).mean()) for k in range(3))
    er, eg, eb = rgb
    val = max(abs(np.log((r / g) / (er / eg))), abs(np.log((b / g) / (eb / eg))))
    return Result(val, limit, val <= limit, f"disk colour R:G:B {r / g:.2f}:1:{b / g:.2f} (expected {er / eg:.2f}:1:{eb / eg:.2f})",
                  where=f)


FRINGE_SAT = 0.75  # a pixel this saturated (max - min over max) round a limb is a colour fringe, not a body's colour
                   # (Titan's own orange haze and blue outer haze, backlit, reach 0.6: titan04-composite)


@check("limb_fringe", kinds=("composite", "movie"), default=("composite",),
       about="a band of one colour round a body's limb (channels apart there: a red and gray ring round Titan)")
def limb_fringe(p, limit=0.05):
    """Round the biggest lit body (its outline closed, a band 12 % of its radius each side of the limb), the share of
    the pixels with some light (over 8 % of the picture's 99.5th percentile) that are strongly one colour (saturation
    over FRINGE_SAT). Titan in front of Dione (N1650468075_1, 130TI MUTUALEVE006) with its haze ring left on Dione's
    alignment drew a red band and a gray one: 0.18; lined up, 0.0. Natural limbs, Titan's backlit haze included, sit at 0."""
    import cv2
    import numpy as np
    f = p.main()
    a = p.load(f)
    cov = a[..., 3] > 0
    if not cov.any():
        return Result(None, limit, True, "no picture")
    rgb = a[..., :3].astype(np.float32)
    lum = rgb.mean(axis=2)
    top = float(np.percentile(lum[cov], 99.5))
    lit = (cov & (lum > 0.15 * top)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(lit, connectivity=8)
    if n < 2:
        return Result(None, limit, True, "nothing lit")
    body = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    body = cv2.morphologyEx(body, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    r = max(int(np.sqrt(body.sum() / np.pi) * 0.12), 4)
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    ring = (cv2.dilate(body, disk) > 0) & ~(cv2.erode(body, disk) > 0) & cov & (lum > 0.08 * top)
    if ring.sum() < 50:
        return Result(None, limit, True, "no limb to judge")
    mx = rgb.max(axis=2)
    sat = (mx - rgb.min(axis=2)) / np.maximum(mx, 1)
    share = float((sat[ring] > FRINGE_SAT).mean())
    return Result(round(share, 4), limit, share <= limit, f"{share:.1%} of {int(ring.sum())} limb pixels strongly one colour",
                  where=f)


@check("lost_channel", kinds=("composite",), default=("composite",),
       about="a colour set drawn with a channel the downlink lost most of (stripes of colour, or the set drawn gray)")
def lost_channel(p, limit=0.25):
    """The most any channel the composite was drawn with lost of its lit picture in the downlink (its report's
    lost_share, color_image.lost_on_lit, after stacking), held to limit (color_image.LOST_MOST), when the set has a
    a channel could be left out with two others still drawn (else the set keeps it rather than turn gray). 139TI
    SFAD002's N1666107581_1 set drew its GRN frame N1666107621_3 with 81 % of its lit picture lost: white and coloured
    stripes over Titan. A commit whose report has no lost_share (before it was reported) is judged by its lost_px,
    every channel's lost pixels together on the 1024 px grid over the frame: at least the worst channel's."""
    f = p.main()
    rep = p.report(f)
    shares = rep.get("lost_share") or [(rep.get("lost_px") or [0])[0] / (1024 * 1024)]
    worst = max(shares)
    # (no channel to leave out: fewer than two would stay whole, so the set is drawn as it was, in colour)
    ok = worst <= limit or ("lost_share" in rep and sum(v <= limit for v in shares) < 2)
    return Result(round(worst, 4), limit, ok, f"most lost of a channel drawn: {worst:.0%}"
                  + (f"; left out: {', '.join(rep['dropped'])}" if rep.get("dropped") else ""), where=f)


DIMMED = 0.8   # the biggest lit body's 99th percentile under this share of white, with another body beside it: dimmed


@check("body_dimmed", kinds=("composite",), default=("composite",),
       about="the picture's main body drawn dim because a smaller, brighter body beside it set the white")
def body_dimmed(p, limit=DIMMED):
    """When the picture has another lit body (100 px or more) beside its biggest one: the biggest body's 99th
    percentile brightest channel, as a share of white. Titan with Tethys at the frame's edge (139TI SFAD002,
    N1666108461_1): Tethys set the white and Titan read olive, 0.68; its white from Titan, 0.98. A body alone is not
    judged (its own white is the picture's)."""
    import cv2
    import numpy as np
    f = p.main()
    a = p.load(f)
    cov = a[..., 3] > 0
    if not cov.any():
        return Result(None, limit, True, "no picture")
    lum = a[..., :3].astype(np.float32).max(axis=2)
    top = float(np.percentile(lum[cov], 99.5))
    lit = (cov & (lum > 0.15 * top)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(lit, connectivity=8)
    if n < 3:
        return Result(None, limit, True, "one body")
    order = 1 + np.argsort(-st[1:, cv2.CC_STAT_AREA])
    if not any(st[k, cv2.CC_STAT_AREA] >= 100 for k in order[1:]):
        return Result(None, limit, True, "one body")
    level = float(np.percentile(lum[lab == order[0]], 99)) / 255
    return Result(round(level, 3), limit, level >= limit, f"main body's highlights at {level:.0%} of white", where=f)


BLOWN = 0.5   # share of the biggest lit body at white in some channel that fails body_blown


@check("body_blown", kinds=("composite", "still"), default=("composite",),
       about="the body that fills the picture blown to white or flat cream (its own light left out of the white)")
def body_blown(p, limit=BLOWN):
    """The share of the picture's biggest lit body at white in some channel (254 or more). #714's neighbour rule left
    the body the picture shows out of its own white twice: Enceladus filling a WAC frame whose label target, Saturn,
    is 5,085 px off it (120EN FP3SPMAP001, W1635842872_1), drawn a blank white disk, 0.99; and Saturn, listed again by
    the bodies table beside its target place, washed to flat cream in a 2014 WAC colour set (W1730569107_1), 0.77.
    Today and with the fix 0 and 0.05. Half the body is the limit: a body the camera saturated over a third of
    (saturn07-deck, 0.38) passes."""
    import cv2
    import numpy as np
    f = p.main()
    a = p.load(f)
    cov = a[..., 3] > 0
    if not cov.any():
        return Result(None, limit, True, "no picture")
    rgb = a[..., :3]
    lum = rgb.astype(np.float32).max(axis=2)
    top = float(np.percentile(lum[cov], 99.5))
    lit = (cov & (lum > 0.15 * top)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(lit, connectivity=8)
    if n < 2:
        return Result(0.0, limit, True, "nothing lit", where=f)
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    share = float((lum[lab == k] >= 254).mean())
    return Result(round(share, 4), limit, share <= limit, f"{share:.1%} of the biggest lit body at white", where=f)
