"""
A pass drawn far darker than its own pictures as stills, because one bright stretch of it sets the brightness of all of
it (Sam 12-07: the Iapetus flyby 049IA ORSHIRES001's wide-angle pass, its dark terrain a near-black strip for 13 of 19
frames while each frame's still is a well exposed surface; 12-02: "one very bright frame is all it takes").

  scene_dark     the share of the sampled frames drawn far darker than their own still: a movie frame's lit median
                 under DARK of its still's; a mosaic as it builds (its picture so far at that frame) with nothing in
                 it over DARK_TOP of 255. Only frames whose still is itself well lit (lit median STILL_LIT or more) are
                 counted, so a night side, a faint ring or a plume, dim as a still too, is never asked to be bright.
  scene_bright   the other side (taste call 31: a night side as dim as its still): the share of the sampled movie
                 frames drawn over BRIGHT times their still's lit median, and at least BRIGHT_LEAST levels over it.
  scene_step     no pumping: the largest step in brightness the scale itself puts between two frames in a row, as
                 the ratio of their display levels (a movie's frame whites, a mosaic so far's gains, on the pass's
                 gamma), a single frame's excursion (a flash on its own top) left out. 1.0 on a pass drawn on one
                 scale.

What is measured is kept by the collect hook at build time with the commit's own code (the stills as calibration draws
them, the mosaic so far as so_far draws it); the checks read the movie's frames from the results folder.
"""
import math

from bench_checks import Result, check

SAMPLE = 12        # frames of a pass measured (evenly spread)
STILL_LIT = 64     # a still whose lit median is at least this (of 255) is well lit
DARK = 1 / 3       # a movie frame under this share of its still's lit median is drawn far darker than it
DARK_TOP = 96      # a mosaic so far whose 99th percentile is under this has nothing in it over a dark grey
BRIGHT = 1.5       # a movie frame over this many times its still's lit median ...
BRIGHT_LEAST = 24  # ... and this many levels over it is drawn far brighter than it
MIN_LIT = 400      # lit pixels a picture needs to be measured


def lit_level(grey, inside=None):
    """(lit median, 99th percentile) of a picture's brightness (2-D, 0-255) over its lit pixels: those over a fifth
    of its 99th percentile, inside its alpha; None when under MIN_LIT are lit."""
    import numpy as np
    v = grey[inside] if inside is not None else grey.ravel()
    if v.size < MIN_LIT:
        return None
    top = float(np.percentile(v, 99))
    lit = v[v > 0.2 * top]
    if lit.size < MIN_LIT or top < 2:
        return None
    return float(np.median(lit)), top


def _picks(n):
    k = min(n, SAMPLE)
    return sorted({round(i * (n - 1) / max(1, k - 1)) for i in range(k)})


def _still_level(ctx, fr, gap):
    """One frame's own still (calibration.load_linear, calibration.tone: a single picture's rules), measured."""
    import numpy as np
    om = ctx.om
    cal, st = om.calibration, om.stacking
    whole = st.load_hdr(fr[0], gap, valid=True, clipped=True, note={})
    lbl, iof = whole[0], whole[1]
    clip = whole[4] if len(whole) > 4 else None
    share = float(np.mean(clip)) if clip is not None else 0.0
    got = cal.load_linear([lbl], [None], [iof], floor=cal.saturated_floor(share), glow=cal.saturated_glow(share))
    if got is None:
        return None
    shown = cal.tone(got[0], got[1], got[2], night=got[3] if len(got) > 3 else None)
    shown = [np.asarray(x) for x in shown] if isinstance(shown, (list, tuple)) else [np.asarray(shown)]
    grey = np.max(np.stack([x.max(axis=2) if x.ndim == 3 else x for x in shown]), axis=0)
    return lit_level(grey)


@check("scene_dark", kinds=("movie", "mosaic"), default=True, owner="movie brightness thread", worse_by=0.25,
       about="frames drawn far darker than their own stills: one bright stretch sets the whole pass's brightness")
def scene_dark(p, limit=0.25):
    got = p.collected("scene_dark")
    if not got or not got.get("frames"):
        return Result(None, limit, True, "nothing to judge (no well measured frames, or built without the collect hook)")
    rows, dark, judged = got["frames"], [], 0
    for name, r in sorted(rows.items()):
        still = r.get("still")
        if not still or still[0] < STILL_LIT:
            continue
        if got.get("kind") == "mosaic":
            shown = r.get("so_far")
            if not shown:
                continue
            judged += 1
            if shown[1] < DARK_TOP:
                dark.append((name, shown[1], still[0]))
        else:
            import os
            if not os.path.exists(os.path.join(p.folder, name)):
                continue
            a = p.load(name)
            shown = lit_level(a[..., :3].max(axis=2), a[..., 3] > 0)
            if not shown:
                continue
            judged += 1
            if shown[0] < DARK * still[0]:
                dark.append((name, shown[0], still[0]))
    if not judged:
        return Result(None, limit, True, "no sampled frame's still is well lit: nothing asked to be bright")
    share = len(dark) / judged
    worst = min(dark, key=lambda d: d[1] / d[2]) if dark else None
    what = "top of the mosaic so far" if got.get("kind") == "mosaic" else "lit median"
    return Result(round(share, 3), limit, share <= limit,
                  f"{len(dark)} of {judged} sampled frames far darker than their stills"
                  + (f"; worst {worst[0]}: {what} {worst[1]:.0f}, its still's lit median {worst[2]:.0f}" if worst else ""),
                  where=worst[0] if worst else None, judged=judged,
                  values={d[0]: [round(d[1]), round(d[2])] for d in dark})


@check("scene_bright", kinds=("movie",), default=True, owner="movie brightness thread", worse_by=0.25,
       about="movie frames drawn far brighter than their own stills (a night side, a glow or noise lifted)")
def scene_bright(p, limit=0.25):
    got = p.collected("scene_dark")
    if not got or not got.get("frames") or got.get("kind") == "mosaic":
        return Result(None, limit, True, "nothing to judge")
    import os
    over, judged = [], 0
    for name, r in sorted(got["frames"].items()):
        still = r.get("still")
        if not still or not os.path.exists(os.path.join(p.folder, name)):
            continue
        a = p.load(name)
        shown = lit_level(a[..., :3].max(axis=2), a[..., 3] > 0)
        if not shown:
            continue
        judged += 1
        if shown[0] > BRIGHT * still[0] and shown[0] - still[0] > BRIGHT_LEAST:
            over.append((name, shown[0], still[0]))
    if not judged:
        return Result(None, limit, True, "no sampled frame measured")
    share = len(over) / judged
    worst = max(over, key=lambda d: d[1] / max(d[2], 1)) if over else None
    return Result(round(share, 3), limit, share <= limit,
                  f"{len(over)} of {judged} sampled frames far brighter than their stills"
                  + (f"; worst {worst[0]}: lit median {worst[1]:.0f}, its still's {worst[2]:.0f}" if worst else ""),
                  where=worst[0] if worst else None, judged=judged,
                  values={d[0]: [round(d[1]), round(d[2])] for d in over})


@check("scene_step", kinds=("movie", "mosaic"), default=True, owner="movie brightness thread", worse_by=0.25,
       about="brightness pumping: the scale stepping from one frame to the next")
def scene_step(p, limit=1.35):
    got = p.collected("scene_dark")
    if not got or got.get("scale") is None:
        return Result(None, limit, True, "nothing to judge")
    levels = got["scale"]   # each frame's white (or 1 / gain) in order, the pass's white = 1; gamma
    gamma = got.get("gamma") if isinstance(got.get("gamma"), (int, float)) else 2.2
    filters = got.get("filters") if got.get("kind") != "mosaic" else None
    worst, at = 1.0, None
    # (a movie's frames of one filter among themselves, as the scale follows them: frame_whites)
    for f in (dict.fromkeys(filters) if filters and len(filters) == len(levels) else [None]):
        ks = [k for k in range(len(levels)) if f is None or filters[k] == f]
        mine = [levels[k] for k in ks]
        # (one frame on a white of its own between two that agree is a flash drawn on its own top, as bright on screen
        # as its neighbours: not a step of the movie's brightness. The running median of three takes it out)
        mine = [sorted(mine[max(0, j - 1):j + 2])[1] if 0 < j < len(mine) - 1 else mine[j] for j in range(len(mine))]
        for j in range(1, len(mine)):
            a, b = mine[j - 1], mine[j]
            if not (a and b):
                continue
            step = math.exp(abs(math.log(a / b)) / gamma)
            if step > worst:
                worst, at = step, ks[j]
    return Result(round(worst, 3), limit, worst <= limit,
                  "one scale for the pass" if at is None else
                  f"largest step {worst:.2f}x in display level, into frame {at}", where=None if at is None else f"frame {at}")


@scene_dark.collect
def _levels(ctx):
    """Each sampled frame's own still, measured, and for a mosaic its picture so far at that frame; the scale's
    brightness through the pass. (measure v2)"""
    u, om = ctx.unit, ctx.om
    if u is None or u.get("kind") == "mosaic_movie" or not u.get("frames"):
        return None
    mosaic = bool(u.get("kind") == "mosaic" and u.get("mosaic"))
    if not mosaic and not (u.get("movie") and not u.get("mosaic")):
        return None
    import numpy as np
    frames = u["frames"]
    gap = u.get("repeat_gap", om.mosaic_benchmark.REPEAT_GAP)
    p = om.plan(u, ctx.cache)
    scale = p["display_scale"]
    white = float(scale.get("white") or 0.0)
    out, errors = {}, []
    for j in _picks(len(frames)):
        row = {}
        try:
            row["still"] = _still_level(ctx, frames[j], gap)
        except Exception as e:   # noqa: BLE001  (that frame unmeasured; the others stand)
            errors.append(f"{frames[j][1]}: {type(e).__name__}: {e}"[:200])
        if mosaic:
            try:
                im, _ = om.so_far(u, j, ctx.cache)
                if im is not None:
                    a = np.asarray(im.convert("RGBA"))
                    row["so_far"] = lit_level(a[..., :3].max(axis=2), a[..., 3] > 0)
            except Exception as e:   # noqa: BLE001
                errors.append(f"so far at {j}: {type(e).__name__}: {e}"[:200])
        out[f"frame{j:03d}.webp"] = row
    if mosaic:
        gains = p.get("step_gain") or {}
        levels = [1.0 / float(gains.get(str(k), 1.0)) for k in range(len(frames))]
    else:
        whites = scale.get("frame_white") or {}
        levels = [float(whites.get(fr[1], white)) / white if white > 0 else 1.0 for fr in frames]
    return {"kind": "mosaic" if mosaic else "movie", "frames": out, "scale": [round(v, 4) for v in levels],
            "filters": [fr[2] for fr in frames], "gamma": scale.get("gamma"), **({"errors": errors} if errors else {})}
