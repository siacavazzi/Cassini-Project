"""The passes whose scale PR 690 (obs_mosaic._lost_out, LOST_SHARE) can move, for the redraw.

pass_scale now leaves out the pixels a frame lost in downlink when that frame lost LOST_SHARE (1%) or more. A cached
plan (PLAN_FILE) keeps the scale it was made with, so a pass changes only when its plan is made again. This lists the
passes in a cache whose tile reports show a frame that lost LOST_SHARE or more (the reports' "lost"): the only passes
whose scale can move. Some of them come out with the same scale (their lost frames were not among the ones measured,
or the 1st percentile was already on the sky): their tiles keep their names and nothing is drawn again.

  python web/frames/lost_pixels_passes.py list CACHE_VERSION_DIR > passes.txt
      (CACHE_VERSION_DIR: the cache's obs-vNNN-qNN folder) one pass folder name a line
  python web/frames/lost_pixels_passes.py aside CACHE_VERSION_DIR passes.txt
      moves each listed pass's PLAN_FILE to PLAN_FILE + ".before690" (kept, not deleted), so the redraw makes it again
  python web/frames/lost_pixels_passes.py changed CACHE_VERSION_DIR passes.txt
      after the redraw made the plans again: the passes whose display_scale differs from the one put aside (these are
      the ones whose pictures changed, for the publisher's key list and the purge)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import obs_mosaic as om  # noqa: E402

ASIDE = ".before690"


def candidates(root):
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if not os.path.isfile(os.path.join(d, om.PLAN_FILE)):
            continue
        worst = 0.0
        for rep in glob.glob(os.path.join(d, om.REPORTS_FILE.format("*"))):
            try:
                tiles = json.load(open(rep))
            except (OSError, ValueError):
                continue
            for t in (tiles.values() if isinstance(tiles, dict) else tiles):
                worst = max(worst, float((t or {}).get("lost") or 0))
        if worst >= om.LOST_SHARE:
            yield name


def main(argv):
    if len(argv) < 2 or argv[0] not in ("list", "aside", "changed"):
        sys.exit(__doc__)
    root = argv[1]
    if argv[0] == "list":
        for name in candidates(root):
            print(name)
        return
    names = [ln.strip() for ln in open(argv[2]) if ln.strip()]
    for name in names:
        plan = os.path.join(root, name, om.PLAN_FILE)
        if argv[0] == "aside":
            if os.path.isfile(plan):
                os.replace(plan, plan + ASIDE)
            continue
        try:
            old = json.load(open(plan + ASIDE))["display_scale"]
            new = json.load(open(plan))["display_scale"]
        except (OSError, ValueError, KeyError):
            print(f"{name}\tnot made again yet", file=sys.stderr)
            continue
        if old != new:
            print(name)


if __name__ == "__main__":
    main(sys.argv[1:])
