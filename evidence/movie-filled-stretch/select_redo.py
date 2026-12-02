"""Frames to remake for PR 650 (filled_black, FILLED_GAIN 3) without a global version bump.

Reads a cache's pass plans (obs-vNNN-q95/*/plan4.json, written as the farm builds) and prints the frame ids of every
pass the change can touch: every balanced filled pass (display_scale "filled", gamma 1.5). The plan keeps only the
widest band's range (white), so a low-contrast band beside a wide one (review: CB3 .0526-.0745 beside MT1 .010-.20)
cannot be told from it; every such pass is listed.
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
        for t in glob.glob(os.path.join(os.path.dirname(plan), "tiles-*", "*.json")):
            try:
                fid = json.load(open(t)).get("id")
            except (OSError, ValueError):
                continue
            if fid:
                out.add(fid)
print("\n".join(sorted(out)))
