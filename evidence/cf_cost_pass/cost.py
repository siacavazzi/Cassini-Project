#!/usr/bin/env python3
"""Dollars from analyze.mjs output: billed requests per viewer-minute in a viewer mix, priced at Cloudflare's
12-08 list prices. usage: cost.py before.json [after.json]"""
import json, sys

W, R2 = 0.30, 0.36          # $ per million: Worker requests past 10M/month, R2 Class B reads past 10M/month
# the viewer mix: share of viewer-minutes spent like each recorded session (phone = a phone viewer playing at 600x)
MIX = {"landing": .25, "play60": .15, "play600": .15, "play3600": .05, "movie": .05, "mosaic": .05, "jump": .05,
       "windows": .05, "phone": .20}
DAY = 100_000 * 5           # a front-page day: 100,000 visitors x 5 minutes


def rate(path, cat=None):
    rows = {o["session"]: o for o in json.load(open(path))}
    def r(o):
        if cat is None:
            return o["billed_per_min"]
        return sum(v["n"] for k, v in o["by"].items() if k.startswith(cat)) / o["minutes"]
    return sum(MIX[s] * r(rows[s]) for s in MIX), {s: round(r(rows[s]), 1) for s in MIX}


def dollars(per_min, minutes, edge_hit):
    req = per_min * minutes
    return req / 1e6 * (W + R2 * (1 - edge_hit)), req


for p in sys.argv[1:]:
    tot, per = rate(p)
    print(f"{p}: {tot:.0f} billed requests per viewer-minute in the mix  {per}")
    for hit in (0.0, 0.5, 0.9):
        d, req = dollars(tot, DAY, hit)
        print(f"   front-page day (500k viewer-minutes), edge hit {hit:.0%}: {req/1e6:.0f}M requests, ${d:.0f}")
    for cat in ("tables (steady_table)", "single frames", "movie pictures", "mosaic pictures", "colour pictures", "404s", "tables", "manifest"):
        t, _ = rate(p, cat)
        print(f"   {cat:24} {t:6.1f}/min  {100*t/tot:4.1f}%")
