"""
A pass judged the same kind however busy the process is with SPICE (kind_steady).

The pass kind (movie, mosaic, mosaic movie, frames) decides which pictures the build draws, what the published tables
say and what a frame server answers. The ring rule (obs_mosaic._ring_held) asks SPICE while it judges, and SPICE is
one pool of kernels per process, loaded a year at a time. A frame server whose colour sets loaded other years under
a lock of their own swapped the kernels out under the rule, the rule had no answer, and 007RI_AZSCNLOPH001 N_1 came
out a mosaic on that server and a held movie in the build and the published tables. The window asked the server for
the movie's steady table, got none, and showed one raw frame, nearly white (12-12). Nothing in the pictures shows
this: the build's own pictures are right. So the collect hook judges the item's observation twice in the build, once
quiet and once with another thread loading other years of kernels the way colour sets do, and the check compares.
"""
import threading
import time

from bench_checks import Result, check

CHURN_PAUSE = 0.002   # s between the other thread's loads (it loads and lets go, as colour sets do frame by frame)


@check("kind_steady", kinds=("movie", "mosaic", "mosaic_movie"), default=True, owner="ring held view thread",
       worse_by=0.0,
       about="a pass judged one kind by the build and another by a busy frame server: the window asks for pictures "
             "the server has no table for and shows one raw frame instead (007RI AZSCNLOPH001, Sam 12-12)")
def kind_steady(p, limit=0):
    """How many of the observation's passes come out another kind, or with other frames, when another thread loads
    other years of SPICE kernels while the observation is judged (0: none)."""
    got = p.collected("kind_steady") or {}
    if got.get("error") or got.get("quiet") is None:
        why = got.get("error") or ("built without the kind_steady collect hook" if not got else "no pass to judge")
        return Result(None, limit, True, f"nothing to judge: {why}")
    quiet = {tuple(x[:1]): tuple(x) for x in got["quiet"]}
    busy = {tuple(x[:1]): tuple(x) for x in got["busy"]}
    differ = sorted(k[0] for k in quiet.keys() | busy.keys() if quiet.get(k) != busy.get(k))
    shown = "; ".join(f"pass {k}: {quiet.get((k,), ('-', None, 0))[1:]} quiet, {busy.get((k,), ('-', None, 0))[1:]} "
                      f"busy" for k in differ[:4])
    return Result(len(differ), limit, len(differ) <= limit,
                  f"{len(differ)} of {len(quiet)} passes judged otherwise while another thread swapped SPICE kernels"
                  + (f" ({shown})" if differ else f" ({got.get('loads', 0)} loads meanwhile)"),
                  where=f"pass {differ[0]}" if differ else None, judged=len(quiet))


@kind_steady.collect
def _judged_busy(ctx):
    """{quiet: [[pass, kind, frames]], busy: the same judged with kernels being swapped, loads: how many swaps}."""
    om, u = ctx.om, ctx.unit
    if u is None:
        return {"quiet": None}
    import bootleg_autonav as ba
    import color_image as ci
    key = tuple(u["key"][:3])

    def judged():
        with om._lock:
            om._units.pop(key, None)
        getattr(om, "_ring_helds", {}).clear()
        return [[v["key"][3], v["kind"], len(v["frames"])] for v in om.units(*key)]

    quiet = judged()
    year = time.gmtime(u["frames"][0][3]).tm_year
    stop, loads = threading.Event(), [0]

    class Label:   # a frame of another year, as a colour set's frame is to _year_kernels
        def __init__(self, y):
            self.info = {"IMAGE_TIME": f"{y}-001T00:00:00"}

    def churn():
        k = 0
        while not stop.is_set():
            with ci.spice_lock:
                ci._year_kernels(Label(year + (1 if k % 2 else -1)))
            loads[0] += 1
            k += 1
            time.sleep(CHURN_PAUSE)

    th = threading.Thread(target=churn, daemon=True)
    th.start()
    try:
        busy = judged()
    finally:
        stop.set()
        th.join()
        with ci.spice_lock:
            ba.unload_kernels()
            import label_handler
            label_handler.cur_year = None
        judged()   # (the rest of the build sees the observation as judged quietly)
    return {"quiet": quiet, "busy": busy, "loads": loads[0]}
