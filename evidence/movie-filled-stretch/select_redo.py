"""Frames to remake for PR 650 (filled_black, FILLED_GAIN 3) without a global version bump.

Reads a cache's pass plans (obs-vNNN-q95/*/plan4.json, written as the farm builds) and prints the frame ids of every
pass the change can touch: a balanced filled pass (display_scale "filled", gamma 1.5) with some filter's black over
half its white range. The rule changes a pass only when a filter's black is over 2/3 of its top, i.e. over twice its
own range; a filter's range is at most the pass's white, so black over half the white is a superset with room to spare.
Ids come from the pass's tile reports (tiles-*/N.json "id"), so it needs no repository or data access.

    python select_redo.py <cache root> [<cache root> ...] > frames.txt
"""
import glob
import json
import os
import sys

out = set()
for root in sys.argv[1:]:
    for plan in glob.glob(os.path.join(root, "obs-v*", "*", "plan4.json")):
        try:
            s = json.load(open(plan)).get("display_scale") or {}
        except (OSError, ValueError):
            continue
        if not isinstance(s, dict) or not s.get("filled") or s.get("gamma") != 1.5:
            continue
        white = float(s.get("white") or 0.0)
        blacks = [float(v) for v in (s.get("blacks") or {}).values()]
        if not blacks or white <= 0 or max(blacks) <= 0.5 * white:
            continue
        for t in glob.glob(os.path.join(os.path.dirname(plan), "tiles-*", "*.json")):
            try:
                fid = json.load(open(t)).get("id")
            except (OSError, ValueError):
                continue
            if fid:
                out.add(fid)
print("\n".join(sorted(out)))
