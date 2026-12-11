"""
The Movie Editor's steps (editor_steps): stepping a pass in the editor, frame by frame, never shows the picture of the
step before (Sam 12-10: Jupiter's 2000 approach movie, C23RI RMOV001, stepped through 373 frames for 66 pictures, and
the hexagon mosaic movie 175SA NPOLMAP001 479 for 63; repeat_frames only judged the film of a movie pass, never the
editor's list nor a mosaic movie).

The steps are the commit's own editor list (export.plan with list=1, the pass's camera, its stretch, the cache the
item was built in). A movie pass's steps are judged on its pictures (frameNNN.webp, frame N of the pass: a repeat
exposure the pass leaves out shows the frame it is stacked into, obs_mosaic.unit_of). A mosaic movie's are judged by
the commit's own same-picture rule for its rolling pictures (obs_mosaic.rolling_runs: the same layout of the same
tiles, so the same picture, byte for byte; a left-out frame plays as the pass's newest listed frame at it), since
the item draws only a few of them.
"""
import time

from bench_checks import Result, check

SAME = 2   # levels: two pictures within this everywhere are one picture (an encoder's rounding)


@check("editor_steps", kinds=("movie", "mosaic_movie", "mosaic"), default=("movie", "mosaic_movie"), worse_by=0.0,
       about="stepping the pass in the Movie Editor shows the same picture again (Sam 12-10: never repeat frames)")
def editor_steps(p, limit=0):
    got = p.collected("editor_steps") or {}
    if got.get("error"):
        raise RuntimeError(got["error"])
    steps = got.get("steps")
    if not steps:
        raise RuntimeError("the editor listed none of the pass's frames")
    reps, where = 0, []
    if got.get("kind") == "mosaic_movie":
        keys = got["keys"]
        for i in range(1, len(steps)):
            if keys[i] is not None and keys[i] == keys[i - 1]:
                reps += 1
                where.append(f"{steps[i - 1]}={steps[i]}")
        how = "by the commit's rolling_runs"
    else:
        import numpy as np
        prev = None
        for j in steps:
            name = f"frame{j:03d}.webp"
            try:
                a = p.load(name)
            except Exception:   # noqa: BLE001  (a frame with no picture: nothing to compare)
                prev = None
                continue
            if prev is not None and a.shape == prev[1].shape and \
                    int(np.abs(a.astype(np.int16) - prev[1].astype(np.int16)).max()) <= SAME:
                reps += 1
                where.append(f"{prev[0]}={name}")
            prev = (name, a)
        how = "on the pictures"
    return Result(reps, limit, reps <= limit,
                  f"{reps} of {len(steps)} editor steps show the picture of the step before ({how})", where=where[:6] or None)


@editor_steps.collect
def _editor_list(ctx):
    """The commit's editor list of the item's pass: the pass's frame number each step shows, and for a mosaic movie
    the commit's run of it (None: a frame of no run)."""
    import importlib
    # (at the size the item's pictures are made: the plan knows a movie frame's picture from the report beside it,
    # obs_mosaic.movie_shown; a mosaic movie's item counts as a mosaic, so it names this check)
    u = ctx.unit
    if u is None or not u.get("frames") or not (u.get("movie") or u.get("kind") == "mosaic_movie"):
        return None
    export = importlib.import_module("export")
    iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(s))
    first, last = float(u["frames"][0][3]), float(max(u.get("last") or 0, u["frames"][-1][3]))
    opt = export.options({"from": [iso(first - 1)], "until": [iso(last + 1)], "cams": [u["key"][2]], "pictures": ["movie"],
                          "list": ["1"], "size": [str(ctx.size)], "fps": ["auto"]})
    pics = export.plan(opt, ctx.cache)["pictures"]
    steps = []
    for e in pics:
        found = ctx.om.unit_of(e["id"])
        if found and found[1] >= 0 and tuple(found[0]["key"]) == tuple(u["key"]):
            steps.append(found[1])
    out = {"kind": u.get("kind"), "steps": steps}
    if u.get("kind") == "mosaic_movie":
        runs = ctx.om.kept_rolling_runs(u, ctx.cache) if hasattr(ctx.om, "kept_rolling_runs") else None
        if runs is None:
            runs = ctx.om.rolling_runs(u, ctx.cache)
        out["keys"] = [runs.get(u["frames"][j][1]) for j in steps]
    return out


ITEMS = [
    {"name": "jupiter-rmov-steps", "kind": "pass", "frame": "N1355252812_1", "group": "hard",
     "watch": "Jupiter turning, 2000 approach mosaic movie (C23RI RMOV001 NAC, 373 frames, 66 pictures): the Movie "
              "Editor stepped the same picture again and again (Sam 12-10); editor_steps",
     "checks": {"editor_steps": True, "repeat_frames": False, "odd_frame": False}},
]
