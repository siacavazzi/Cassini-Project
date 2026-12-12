"""
Pipeline failure check (Sam 2026-12-12, the silent-failure audit before launch: "make it throw a proper error instead
of swallowing the problem and exporting a bad picture"). The pipeline records every fallback it takes for a reason
that is not the frame's own (failures.py: a tile whose making raised, left out of its mosaic and movie; a colour set
whose alignment raised, drawn gray; a set hue that raised; a frame SPICE could not place for want of a kernel, drawn
uncentred; a derotation that raised). Each is a picture published as something other than it should be. A frame's
own answers (a sky frame, a body behind the camera, a close-up) are named outcomes and not counted.

  pipeline_failures   failures recorded while the item's pictures were drawn, on its own frames. Limit 0.

The 12-12 audit found these in the published v174 hub: 46 tiles of 11 passes left out of their mosaics and movies by
"FileNotFoundError ... ui-audit/nodata" (a test server on the hub with an empty frames folder, 12-10), and 6 tiles of
2 MUTUALEVE passes by a stored SPKINSUFFDATA the 2010 kernels no longer give. Items: titan-globmap-left-out (one of the
11 passes) and janus-mutualeve-stale (one of the 2).
"""
from bench_checks import Result, check


@check("pipeline_failures", kinds=("still", "composite", "movie", "mosaic", "mosaic_movie"), default=True,
       owner="silent-failure audit", worse_by=0.0,
       about="a fallback taken for a failure, not the frame's own answer: a tile left out, a set drawn gray, a frame "
             "uncentred because a kernel or the code failed")
def pipeline_failures(p, limit=0):
    got = p.collected("pipeline_failures")
    if got is None:
        return Result(None, limit, True, "the build kept no failure record (collect hook missing)")
    n = len(got)
    kinds = {}
    for e in got:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    where = ", ".join(sorted({f for e in got for f in e["frames"]})[:3]) or None
    return Result(n, limit, n <= limit,
                  f"{n} failures recorded drawing the item ({', '.join(f'{k} x{v}' for k, v in kinds.items()) or 'none'})"
                  + (f": {got[0]['error'][:100]}" if got else ""), where=where)


@pipeline_failures.collect
def _failed(ctx):
    import failures
    it, u = ctx.item, ctx.unit
    frames = [fr[1] for fr in u["frames"]] if u else list(it.get("set") or [it.get("frame")])
    return [{k: e[k] for k in ("kind", "error", "frames", "shown")} for e in failures.for_frames(frames)]


ITEMS = [
    {"name": "titan-globmap-left-out", "kind": "pass", "frame": "N1871514198_1", "group": "hard",
     "watch": "Titan 270TI GLOBMAP001 N, 2017: every tile in the mosaic (3 were left out by a test server's failures)",
     "checks": {"pipeline_failures": {}}},
    {"name": "janus-mutualeve-stale", "kind": "pass", "frame": "N1648397726_1", "group": "hard",
     "watch": "Janus 128JA MUTUALEVE004 N, 2010: the RED, GRN, BL1 tiles placed (a stale SPKINSUFFDATA left them out)",
     "checks": {"pipeline_failures": {}}},
]
